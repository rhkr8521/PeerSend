import CoreTransferable
import Foundation
import UniformTypeIdentifiers

/// 받은 파일 하나
struct Received: Identifiable, Equatable {
    let url: URL
    let size: Int64
    var media = false
    var video = false
    let sender: String
    let time: Date
    var id: String { url.path }
    var name: String { url.lastPathComponent }
}

/// 사진 보관함에서 고른 것. 원본을 앱 안에 잠시 복사해 둔다.
struct PickedMedia: Transferable {
    let url: URL

    static var transferRepresentation: some TransferRepresentation {
        FileRepresentation(importedContentType: .movie) { PickedMedia(url: try Files.keep($0.file)) }
        FileRepresentation(importedContentType: .image) { PickedMedia(url: try Files.keep($0.file)) }
    }
}

/// 받은 파일을 저장하고 찾는다. 따로 고른 폴더가 없으면 파일 앱의 "나의 iPhone > PeerSend"에 저장한다.
final class Files: Store, @unchecked Sendable {
    private struct Entry: Codable {
        let path, sender: String
        let time: Date
    }

    private static let manager = FileManager.default
    private static let copies = manager.temporaryDirectory.appendingPathComponent("outgoing")
    private static let incoming = manager.temporaryDirectory.appendingPathComponent("incoming")
    private static let documents = manager.urls(for: .documentDirectory, in: .userDomainMask)[0].resolvingSymlinksInPath()
    private static let list = manager.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("received.json")

    private let lock = NSLock()
    private var entries: [Entry]
    private var chosen: URL?
    private let changed: @Sendable () -> Void

    init(bookmark: Data?, changed: @escaping @Sendable () -> Void) {
        self.changed = changed
        entries = (try? JSONDecoder().decode([Entry].self, from: Data(contentsOf: Self.list))) ?? []
        for folder in [Self.copies, Self.incoming] { try? Self.manager.removeItem(at: folder) }
        open(bookmark)
    }

    // ===== 저장 폴더 =====

    /// 고른 폴더는 쓰는 동안 계속 열어 둔다.
    func open(_ bookmark: Data?) {
        var stale = false
        let folder = bookmark.flatMap { try? URL(resolvingBookmarkData: $0, bookmarkDataIsStale: &stale) }
        let usable = folder?.startAccessingSecurityScopedResource() == true
        lock.withLock {
            chosen?.stopAccessingSecurityScopedResource()
            chosen = usable ? folder : nil
        }
    }

    static func bookmark(_ folder: URL) -> Data? {
        let scoped = folder.startAccessingSecurityScopedResource()
        defer { if scoped { folder.stopAccessingSecurityScopedResource() } }
        return try? folder.bookmarkData()
    }

    var folderName: String? { lock.withLock { chosen?.lastPathComponent } }

    // ===== 보낼 파일 =====

    static func keep(_ file: URL) throws -> URL {
        let folder = copies.appendingPathComponent(UUID().uuidString)
        try manager.createDirectory(at: folder, withIntermediateDirectories: true)
        let target = folder.appendingPathComponent(file.lastPathComponent)
        try manager.copyItem(at: file, to: target)
        return target
    }

    static func forget(_ files: [Outgoing]) {
        for file in files where file.url.path.hasPrefix(copies.path) { try? manager.removeItem(at: file.url.deletingLastPathComponent()) }
    }

    /// 읽을 수 없거나 파일이 아니면 nil. iCloud에만 있는 파일은 내려받는다.
    static func outgoing(_ url: URL) -> Outgoing? {
        let scoped = url.startAccessingSecurityScopedResource()
        defer { if scoped { url.stopAccessingSecurityScopedResource() } }
        var result: Outgoing?
        var failed: NSError?
        NSFileCoordinator().coordinate(readingItemAt: url, options: .withoutChanges, error: &failed) { actual in
            guard let values = try? actual.resourceValues(forKeys: [.isRegularFileKey, .fileSizeKey, .contentTypeKey]), values.isRegularFile == true, let size = values.fileSize,
                  manager.isReadableFile(atPath: actual.path) else { return }
            result = Outgoing(id: url.path, name: url.lastPathComponent.precomposedStringWithCanonicalMapping, size: Int64(size), media: values.contentType.map(isMedia) ?? false, url: url)
        }
        return result
    }

    private static func isMedia(_ type: UTType) -> Bool { type.conforms(to: .image) || type.conforms(to: .movie) }

    // ===== 받기 =====

    func freeSpace() -> Int64 {
        (try? Self.documents.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]))?.volumeAvailableCapacityForImportantUsage ?? .max
    }

    private struct Writing: Part {
        let files: Files
        let name: String
        let path: URL
        let handle: FileHandle

        func write(_ data: Data) throws { try handle.write(contentsOf: data) }

        func finish(sender: String) throws {
            try handle.close()
            try files.save(path, name, sender)
        }

        func discard() {
            try? handle.close()
            try? Files.manager.removeItem(at: path)
        }
    }

    /// 다 받을 때까지는 다른 곳에 보이지 않는다.
    func create(_ file: FileItem) throws -> Part {
        try Self.manager.createDirectory(at: Self.incoming, withIntermediateDirectories: true)
        let path = Self.incoming.appendingPathComponent(UUID().uuidString)
        guard Self.manager.createFile(atPath: path.path, contents: nil) else { throw CocoaError(.fileWriteUnknown) }
        return Writing(files: self, name: file.name, path: path, handle: try FileHandle(forWritingTo: path))
    }

    private func save(_ path: URL, _ name: String, _ sender: String) throws {
        let folder = lock.withLock { chosen } ?? Self.documents
        let base = URL(fileURLWithPath: name)
        var target = folder.appendingPathComponent(name)
        for count in 1... where Self.manager.fileExists(atPath: target.path) { // 이미 있는 파일은 덮어쓰지 않는다
            let suffix = base.pathExtension.isEmpty ? "" : ".\(base.pathExtension)"
            target = folder.appendingPathComponent("\(name.dropLast(suffix.count)) (\(count))\(suffix)")
            if !Self.manager.fileExists(atPath: target.path) { break }
        }
        var failed: NSError?
        var problem: Error?
        NSFileCoordinator().coordinate(writingItemAt: target, error: &failed) { actual in
            do { try Self.manager.moveItem(at: path, to: actual) } catch { problem = error }
        }
        if let problem = problem ?? failed { throw problem }
        remember { $0.append(Entry(path: target.path, sender: sender, time: Date())) }
        changed()
    }

    private func remember(_ edit: (inout [Entry]) -> Void) {
        lock.withLock {
            edit(&entries)
            try? Self.manager.createDirectory(at: Self.list.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? JSONEncoder().encode(entries).write(to: Self.list, options: .atomic)
        }
    }

    // ===== 받은 파일 =====

    /// 새것부터. 앱 폴더의 파일은 이전 버전에서 받은 것도 보여 준다.
    func received() -> [Received] {
        let (known, folder) = lock.withLock { (entries, chosen) }
        // 앱을 업데이트하면 앱 폴더의 경로가 바뀌므로 그 안의 파일은 이름으로 찾는다
        func place(_ path: String) -> String { path.range(of: "/Documents/").map { String(path[$0.upperBound...]) } ?? path }
        let notes = Dictionary(known.map { (place($0.path), $0) }, uniquingKeysWith: { $1 })
        let keys: Set<URLResourceKey> = [.isRegularFileKey, .fileSizeKey, .contentTypeKey, .creationDateKey]
        func item(_ url: URL, _ note: Entry?) -> Received? {
            guard let values = try? url.resourceValues(forKeys: keys), values.isRegularFile == true else { return nil }
            return Received(url: url, size: Int64(values.fileSize ?? 0), media: values.contentType.map(Self.isMedia) ?? false, video: values.contentType?.conforms(to: .movie) ?? false,
                            sender: note?.sender ?? "", time: note?.time ?? values.creationDate ?? .distantPast)
        }
        var result: [Received] = []
        let inside = Self.manager.enumerator(at: Self.documents, includingPropertiesForKeys: Array(keys), options: [.skipsHiddenFiles, .skipsPackageDescendants])
        while let url = inside?.nextObject() as? URL {
            if url.lastPathComponent == "Inbox" { inside?.skipDescendants() } else if let item = item(url, notes[place(url.path)]) { result.append(item) }
        }
        if let folder {
            result += known.filter { $0.path.hasPrefix(folder.path + "/") }.compactMap { item(URL(fileURLWithPath: $0.path), $0) }
        }
        return result.sorted { $0.time > $1.time }
    }

    func delete(_ files: [Received]) {
        for file in files { try? Self.manager.removeItem(at: file.url) }
        let gone = Set(files.map(\.id))
        remember { $0.removeAll { gone.contains($0.path) } }
    }
}
