# Security Policy

## Supported Compilation Security Controls
- **W^X Memory Permissions**: Linux ELF64 binaries emit separate `R-X` (code/rodata) and `RW-` (`.bss` arena) `PT_LOAD` segments with zero `RWX` segments. macOS Mach-O binaries mark `__TEXT` as `R-X` (`maxprot=5, initprot=5`).
- **`--safe` Mode**: Injects hardware traps (`ud2` on x86-64) for division-by-zero and low-address (`< 4096`) null dereferences.
- **`--strict` & `--no-raw-syscall`**: Performs static safety checks and optionally rejects raw `$$` kernel syscalls unless `--unsafe` is explicitly passed.
- **Note**: `--safe` and `--strict` are compile-time/runtime bug-detection aids, not OS security sandboxes.

## Reporting a Vulnerability
Please open a private security advisory on GitHub or report reproducible compiler crashes / miscompilations with a minimal `.axil` reproducer.
