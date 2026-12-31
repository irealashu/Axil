# Axil & Lesil Standard Library Index (v11.0.0)

Single-file signature reference for all **18 Lesil stdlib modules** (`import std.<mod>`) and **Axil core libraries** (`axil-lang/lib/`).

## Lesil Standard Library (`lesil-lang/std/`)

| Module | Import | Exported Functions |
|---|---|---|
| **Core** | `import std.core` | `abs_i64(x)`, `max_val<T>(a, b)`, `min_val<T>(a, b)`, `dec_mul(a_x1000, b_x1000)`, `dec_div(a_x1000, b_x1000)`, `str_to_cstr(lit)`, `i64_to_str(val)` (`INT64_MIN`-safe), `str_len_cstr(ptr)`, `str_concat_cstr(dst, a, b)` |
| **Async** | `import std.async` | `async_init()`, `async_post_result(slot, val)`, `async_poll_dirty()`, `async_clear_dirty()`, `async_read_result(slot)`, `async_spawn_win(fn_ptr, arg)`, `async_join_win(handle)`, `async_wake_looper(looper_ptr)` |
| **Persist** | `import std.persist` | `kv_set_i64(key_slot, val)`, `kv_get_i64(key_slot)`, `kv_save_file(path_cstr, count)`, `kv_load_file(path_cstr, count)` |
| **Verify** | `import std.verify` | `verify_seed(seed)`, `verify_next_i64()`, `verify_assert_eq(actual, expected)`, `verify_assert_true(cond)` |
| **Compose UI** | `import std.ui.compose` | `ui_node_count_init()`, `ui_widget_count()`, `ui_column(bg, pad, gap)`, `ui_row(bg, pad, gap)`, `ui_stack(bg, pad)`, `ui_grid(cols, gap, pad)`, `ui_scroll(bg, pad)`, `ui_card(bg, radius, elev)`, `ui_glass_card(bg, radius, blur)`, `ui_text(fg, font_sp, align)`, `ui_text_labeled(label_ptr, fg, font_sp)`, `ui_button(bg, fg, action_id)`, `ui_button_labeled(label_ptr, bg, fg, action_id)`, `ui_icon_button(bg, icon, action_id)`, `ui_badge(bg, fg, val)`, `ui_chip(bg, fg, action_id)`, `ui_progress_bar(bg, fill, pct)`, `ui_switch(accent, state, action_id)`, `ui_input(bg, fg, radius)`, `ui_list_view(bg, count, action_base)`, `ui_divider(color, dp)`, `ui_spacer(dp)`, `ui_webview(bg)`, `ui_state_set(slot, val)`, `ui_state_get(slot)`, `ui_set_text_str(env, text_idx, cstr_ptr)`, `ui_render_tree(env, activity)`, `ui_destroy_tree(env)`, `ui_haptic_click(env, view)`, `ui_spring_step(cur, target, stiffness)`, `ui_lerp_fixed(a, b, t)`, `theme_m3_dark_*()`, `theme_m3_light_*()` |
| **Android UI** | `import std.ui.android` | Low-level Android Activity/View JNI helpers |
| **Desktop UI** | `import std.ui.desktop` | Win32 / Wayland desktop windowing helpers |
| **WASM UI** | `import std.ui.wasm` | Browser DOM / Canvas WASM bindings |
| **GPU UI** | `import std.ui.gpu` | Native 2D/GPU surface rendering helpers |
| **IO** | `import std.io` | Buffered stdout/stderr/file I/O helpers |
| **Memory** | `import std.mem` | Region bump-pointer arena & slab helpers |
| **Strings** | `import std.str` | Zero-copy UTF-8 string view utilities |
| **Table** | `import std.table` | SoA `table<T>` columnar analytics helpers |
| **Sync** | `import std.sync` | Lock-free ring buffer & thread synchronization |
| **Net** | `import std.net` | TCP/UDP/io_uring/IOCP networking primitives |
| **HTTP** | `import std.http` | Zero-allocation HTTP/1.1 request/response helpers |
| **JSON** | `import std.json` | Zero-allocation JSON parsing/serialization |
| **Crypto** | `import std.crypto` | SHA-256, ChaCha20-Poly1305 & constant-time helpers |

## Axil Core Libraries (`axil-lang/lib/`)

| File | Key Subroutines |
|---|---|
| `axil-lang/lib/std.axil` | `::sum8`, `::cstr_cmp`, `::print_cstr` (prints C-string ptr in RAX), `::assert_eq(actual, expected)` |
| `axil-lang/lib/android.axil` | JNIEnv* vtable offsets (`FindClass=48`, `NewObjectA=240`, `GetObjectClass=248`, `GetMethodID=264`, `CallObjectMethodA=288`, `CallVoidMethodA=504`, `NewGlobalRef=168`, `DeleteGlobalRef=176`, `NewStringUTF=1336`) |
| `axil-lang/lib/android_ui.axil` | AAPCS64 float-safe `CallVoidMethodA`/`NewObjectA` wrappers for `LinearLayout`, `TextView`, `Button`, `GradientDrawable`, `LayoutParams`, `setOnClickListener` |
