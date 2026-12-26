# Contributing to Axil

Thank you for contributing to Axil!

## Development Workflow
1. Run the full automated test suite before and after any compiler change:
   ```bash
   python -m unittest discover -s axil-lang/tests -v
   ```
2. Any optimizer change must pass `-O0` vs `-O2` differential tests (`test_stage1_ir_and_opt.py`).
3. Any ELF64/PE32+/Mach-O/WASM backend change must pass `test_stage2_cross_target.py` and W^X validation (`test_stage3_security_and_fuzz.py`).
4. Any change to `axil-lang/src/axilc.axil` must preserve the 3-stage bootstrap fixed point (`SHA256(stage2) == SHA256(stage3)`).
5. Format `.axil` files with `python axil-lang/tools/axilfmt.py` and lint with `python axil-lang/tools/axillint.py`.
