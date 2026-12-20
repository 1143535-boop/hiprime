struct User { name: String, age: u32 }

fn greeting(user: &User) -> String {
    format!("Hello, {}", user.name)
}

fn birthday(user: &mut User) {
    user.age += 1;
}

async fn load(url: Url) -> Result<Data, NetError> {
    net_get(url).await
}
