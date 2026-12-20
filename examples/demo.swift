struct User {
    let name: String
    var age: Int
}

func greeting(user: User) -> String {
    "Hello, \(user.name)"
}

func birthday(user: inout User) {
    user.age += 1
}

async func load(url: URL) throws -> Data {
    return try await net.get(url)
}
