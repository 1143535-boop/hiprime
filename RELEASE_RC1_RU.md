# Prime 0.1.0rc1 — первый локальный выпуск

Каноническая ветка: RECON REV42, исходная семантика RECON REV41.
Статус: release candidate, не коммерческий production-релиз.

## Требования

Проверенное окружение: Linux x86_64, Python 3.13 со стандартным `venv`, POSIX shell, GCC/Clang для native C11. Для Wasm нужен Clang с wasm32 и wasm-ld; для запуска примера — Node.js с WebAssembly и BigInt. Сам установщик не требует pip, сети или сторонних Python-пакетов. Другие версии Python и ОС не сертифицированы этим выпуском. Компиляторы и Node не включены.

## Установка

Распакуйте архив, перейдите в его корневую папку. Выберите новый каталог установки (существующий не перезаписывается):

```sh
python3 install_prime.py --prefix "$HOME/prime-rc1"
export PATH="$HOME/prime-rc1/bin:$PATH"
prime --version
prime --help
```

Установка проверяет SHA-256 исходного манифеста и копии, сохраняет полный канон, создаёт изолированное окружение без pip и локальный launcher. Путь установки фиксирован: после перемещения установите заново. Для удаления достаточно удалить собственный каталог установки. Не требуется root. Команды `python3 -m compiler_lab.cli ...` в исходном дереве остаются прежними.

## Первая программа

Создайте рабочий каталог вне установки, скопируйте туда файлы `examples/rc1_quickstart/` из архива.

```sh
prime own-program-compile hello.prime --entry hello.main --exe hello.out --compiler cc
./hello.out
```

Результат `RESULT:I:12`. Нативный executable использует существующий протокол `RESULT` / `EFFECTS`; не следует интерпретировать возвращаемое значение функции как код завершения ОС.

## Локальный пакет

```sh
prime own-package-lock prime-package.json --compiler cc --lockfile prime.lock.json
prime own-package-build prime-package.json --exe app.out --compiler cc --incremental --lockfile prime.lock.json
./app.out
prime own-package-build prime-package.json --exe app.out --compiler cc --incremental --lockfile prime.lock.json
```

Результат 12; повторная сборка переиспользует объекты. Lockfile требует тот же закреплённый toolchain, исходники и backend. При изменении исходника пересоздайте lockfile осознанно. Объектная сборка ограничена публичным скалярным ABI.

## Диагностика и карта C11

```sh
prime own-diagnostics app.prime lib.prime --entry app.main --out diagnostics.json
prime own-debug-map app.prime lib.prime --entry app.main --emit-c app.c --out debug.json
```

Для диагностики проверяйте `accepted` в JSON, для сборки — `ok`, а не только exit code CLI. Старый протокол статусов сохранён. Позиции без надёжной привязки — `null`. Debug map относится к не оптимизированному C11, а не DWARF.

## WebAssembly

```sh
prime own-program-wasm scalar.prime --entry scalar.main --wasm scalar.wasm
node -e 'WebAssembly.instantiate(require("fs").readFileSync("scalar.wasm")).then(x=>console.log(x.instance.exports.own_entry(20n).toString()))'
```

Ожидается 41. Wasm freestanding, экспорт `own_entry`, аргументы Int/i64 — JS BigInt. Не все типы/эффекты доступны в Wasm.

## Синтаксис и границы

`module`, `import`, `export fn`, параметры `x:Int`, возвращаемый тип `->Int`, локальные типизированные объявления `x:Int = ...`, `mut` для изменяемых, `if`, `while`, ограниченный `for item in values`, `Option<T>`/`match`, ограниченные generics, `read/mut/take`, typed effects. Примеры и точные границы: `README_RU.md`, `OWN_LANGUAGE_FRONTEND_CONTRACT_R1.md`, контракты GPC/PCR2 в корне архива. Ряд семантических механизмов поддерживается только в узких доказанных подмножествах. GPU/Quantum — эталонные адаптеры, не аппаратный backend. Нет полного debugger/LSP, универсального fuzz-доказательства, самокомпиляции или межплатформенной бинарной воспроизводимости.

## Канон и авторство

В установке остаются все исходные файлы и `CANON/` с историей реконструкции. REV42 не является побайтовой реконструкцией недоступных исторических ревизий. SHA-256 обнаруживает изменение относительно манифеста, но не заменяет цифровую подпись и независимую временную метку. Публичный репозиторий, DOI и лицензия не назначены автоматически. Права на исходники и условия распространения требуют решения автора.
