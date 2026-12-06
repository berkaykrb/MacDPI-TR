import Foundation

enum AppLanguage {
    static var current = UserDefaults.standard.string(forKey: "appLanguage") ?? "en"
}

enum Localizer {
    static var table: [String: String] = {
        guard let url = Bundle.main.url(forResource: "Localization", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let value = try? JSONDecoder().decode([String: String].self, from: data) else { return [:] }
        return value
    }()

    static func text(_ source: String) -> String {
        if AppLanguage.current == "en" {
            if let exact = table[source] { return exact }
            return replace(source, pairs: table)
        }
        if table[source] != nil { return source }
        let reversed = Dictionary(table.map { ($0.value, $0.key) }, uniquingKeysWith: { first, _ in first })
        if let exact = reversed[source] { return exact }
        return replace(source, pairs: reversed)
    }

    private static func replace(_ source: String, pairs: [String: String]) -> String {
        // Only translate full phrases in composed errors. Short profile/status
        // labels use exact matching, so unrelated words and logs are preserved.
        var result = source
        for key in pairs.keys.filter({ $0.count > 15 }).sorted(by: { $0.count > $1.count }) {
            result = result.replacingOccurrences(of: key, with: pairs[key]!)
        }
        for key in pairs.keys.filter({ $0.count <= 15 && $0.hasSuffix(": ") }) where result.hasPrefix(key) {
            result = pairs[key]! + result.dropFirst(key.count)
            break
        }
        return result
    }
}

func L(_ source: String) -> String { Localizer.text(source) }
