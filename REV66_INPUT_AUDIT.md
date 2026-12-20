# REV66 input audit

Both C11 process ABI parsers now reject strtoll conversions consuming no characters. Existing valid arguments and error code 65 are preserved. Eight tests passed, including four compiler/backend matrix cases. Signed overflow, concurrent virtual IO and symbol collision review remain open; no full regression or release acceptance claimed.
