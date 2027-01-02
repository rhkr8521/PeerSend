import PhotosUI
import QuickLook
import SwiftUI

@main
struct PeerSendApp: App {
    @StateObject private var model = Model()
    @State private var photos: [PhotosPickerItem] = []

    var body: some Scene {
        WindowGroup {
            PeerSendView(state: model.state, actions: model)
                .photosPicker(isPresented: $model.pickingPhotos, selection: $photos, maxSelectionCount: Limits.files, matching: .any(of: [.images, .videos]), preferredItemEncoding: .current)
                .fileImporter(isPresented: $model.importing, allowedContentTypes: model.importingFolder ? [.folder] : [.item], allowsMultipleSelection: !model.importingFolder) { result in
                    guard let urls = try? result.get() else { return }
                    if model.importingFolder { urls.first.map(model.setFolder) } else { model.add(urls) }
                }
                .quickLookPreview($model.preview)
                .onChange(of: photos) { items in
                    guard !items.isEmpty else { return }
                    model.add(items)
                    photos = []
                }
                .onOpenURL { if $0.isFileURL { model.add([$0]) } } // 다른 앱에서 "PeerSend에서 열기"
        }
    }
}
