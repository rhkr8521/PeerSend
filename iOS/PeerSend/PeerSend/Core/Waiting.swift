import Foundation

/// 한 번 정해지는 값. 기다리던 쪽이 그만두면 바로 돌아가고, 하던 일은 계속한다.
final class Deferred<Value: Sendable>: @unchecked Sendable {
    private let lock = NSLock()
    private var result: Result<Value, Error>?
    private var waiting: [UUID: CheckedContinuation<Value, Error>] = [:]

    init() {}

    convenience init(_ work: @escaping @Sendable () async throws -> Value) {
        self.init()
        Task.detached { self.complete(await outcome(work)) }
    }

    var isDone: Bool { lock.withLock { result != nil } }

    /// 먼저 정해진 것만 남는다.
    func complete(_ value: Result<Value, Error>) {
        let list = lock.withLock { () -> [CheckedContinuation<Value, Error>] in
            guard result == nil else { return [] }
            result = value
            defer { waiting = [:] }
            return Array(waiting.values)
        }
        list.forEach { $0.resume(with: value) }
    }

    func value() async throws -> Value {
        let id = UUID()
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                let now = lock.withLock { () -> Result<Value, Error>? in
                    if let result { return result }
                    if Task.isCancelled { return .failure(CancellationError()) }
                    waiting[id] = continuation
                    return nil
                }
                if let now { continuation.resume(with: now) }
            }
        } onCancel: {
            lock.withLock { waiting.removeValue(forKey: id) }?.resume(throwing: CancellationError())
        }
    }
}

private func outcome<Value>(_ work: () async throws -> Value) async -> Result<Value, Error> {
    do { return .success(try await work()) } catch { return .failure(error) }
}

/// 시간 안에 끝나지 않으면 연결이 끊긴 것으로 본다.
func within<Value: Sendable>(_ seconds: Double, _ work: @escaping @Sendable () async throws -> Value) async throws -> Value {
    let result = Deferred<Value>()
    let task = Task.detached { result.complete(await outcome(work)) }
    let timer = Task.detached {
        try await Task.sleep(nanoseconds: UInt64(seconds * 1_000_000_000))
        result.complete(.failure(Lost()))
    }
    defer {
        task.cancel()
        timer.cancel()
    }
    return try await result.value()
}

/// 맡긴 일을 차례대로 하나씩 한다.
final class Turns: @unchecked Sendable {
    private let lock = NSLock()
    private var last: Task<Void, Never>?

    func run<Value: Sendable>(_ work: @escaping @Sendable () async throws -> Value) async throws -> Value {
        let result = Deferred<Value>()
        lock.withLock {
            let before = last
            last = Task.detached {
                await before?.value
                result.complete(await outcome(work))
            }
        }
        return try await result.value()
    }
}
