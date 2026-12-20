# REV71 virtual IO isolation

Three evaluators reproduced cross-thread file-state contamination on REV70. ContextVar with token reset in finally isolates independent invocations and restores nested contexts. 16 targeted tests passed, including nested and exception paths. Explicitly shared caller dictionaries remain shared; native OS file concurrency and full regression are not covered.
