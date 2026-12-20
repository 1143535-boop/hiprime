# REV72 function symbol isolation

Private function collisions are resolved deterministically across C11, module objects, debug maps and WASM. Public-public and public-foreign collisions remain rejected to preserve ABI. 16 targeted tests passed. Type/task/generic naming and full regression remain open.
