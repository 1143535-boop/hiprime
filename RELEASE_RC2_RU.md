# Prime 0.1.0rc2 — REV53

Локальный кандидат на выпуск, не опубликован. Установка Linux x86_64, Python 3.13, POSIX; C11: GCC/Clang, Wasm: Clang/wasm-ld и Node.

```sh
python3 install_prime.py --prefix "$HOME/prime-rc2"
export PATH="$HOME/prime-rc2/bin:$PATH"
prime --version
prime --help
```

Из корня распакованного архива:

```sh
prime research-math examples/r3_math/tetration.json
prime research-pauli examples/r3_quantum/multiply.json
```

Компиляция и пакеты: инструкции RELEASE_RC1_RU.md применимы с новым prefix. История RC1 сохранена. R3: шесть конечных контрактов, не универсальное доказательство компилятора. Математика и Pauli — host API, не нативный BigInt или физический QPU. См. R3_05B_FINAL_REV52.md и R3_06_SYMBOLIC_PAULI_CLASS_CERTIFICATE_R1.md.

Проверки: examples/release_rc2_clean_install_rev53.json. Лицензия, права на распространение приложенных исследований и репозиторий требуют решения автора.
