import Foundation
import Security
import UIKit

/// 설정. 접속 키만 키체인에 둔다.
final class Preferences {
    private let defaults = UserDefaults.standard
    private let account = "access_key"

    init() {
        // 1.x의 터널 설정은 새 서버에서 쓸 수 없다. 저장 폴더는 그대로 쓴다
        for name in ["tunnel_host", "tunnel_ssl", "tunnel_token", "use_public_tunnel", "tunnel_subdomain", "lan_name_suffix", "notification_prompt_dismissed"] { defaults.removeObject(forKey: name) }
        SecItemDelete(item("tunnel_token") as CFDictionary)
    }

    var name: String {
        get { defaults.string(forKey: "name") ?? cleanLabel(UIDevice.current.name) }
        set {
            let name = cleanLabel(newValue)
            defaults.set(name.isEmpty ? nil : name, forKey: "name")
        }
    }

    var remote: Bool {
        get { defaults.object(forKey: "remote") as? Bool ?? true }
        set { defaults.set(newValue, forKey: "remote") }
    }

    /// 비어 있으면 공개 서버를 쓴다.
    var ownServer: String {
        get { defaults.string(forKey: "server") ?? "" }
        set { defaults.set(newValue, forKey: "server") }
    }

    var server: String { ownServer.isEmpty ? publicServer : ownServer }

    var folder: Data? {
        get { defaults.data(forKey: "save_folder_bookmark") }
        set { defaults.set(newValue, forKey: "save_folder_bookmark") }
    }

    private func item(_ account: String) -> [CFString: Any] {
        [kSecClass: kSecClassGenericPassword, kSecAttrService: "PeerSend", kSecAttrAccount: account]
    }

    var key: String {
        get {
            var query = item(account), result: CFTypeRef?
            query[kSecReturnData] = true
            guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess, let data = result as? Data else { return "" }
            return String(decoding: data, as: UTF8.self)
        }
        set {
            SecItemDelete(item(account) as CFDictionary)
            guard !newValue.isEmpty else { return }
            var added = item(account)
            added[kSecValueData] = Data(newValue.utf8)
            added[kSecAttrAccessible] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            SecItemAdd(added as CFDictionary, nil)
        }
    }
}
