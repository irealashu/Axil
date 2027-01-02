/**
 * Browser-side Lesil -> Axil lowering pass for Axil & Lesil Studio (v11.1.0).
 * Mirrors lesilc.exe v11.1.0 semantics (hex literals, 0-4 arg fns, early return in if,
 * SoA table<T> + fused |> pipelines, comptime, Material 3 std.ui.compose widgets) so .lesil
 * programs execute live in Studio through executeAxil() with full stdout, strace, x86-64 ASM,
 * ELF64 output, and interactive Material 3 UI preview.
 */

export interface LesilUiWidget {
  kind:
    | 'column'
    | 'row'
    | 'stack'
    | 'grid'
    | 'card'
    | 'glass_card'
    | 'text'
    | 'button'
    | 'badge'
    | 'chip'
    | 'progress'
    | 'switch'
    | 'spacer'
    | 'gradient';
  bg?: string;
  fg?: string;
  meta?: number;
  label?: string;
}

function argbToCss(raw: string | undefined, fallback: string): string {
  if (!raw) return fallback;
  const trimmed = raw.trim();
  const m = trimmed.match(/^0x([0-9a-fA-F]{6,8})$/);
  if (!m) return fallback;
  const hex = m[1].length === 8 ? m[1].slice(2) : m[1];
  return `#${hex}`;
}

export function extractLesilUiPreview(source: string): LesilUiWidget[] {
  const widgets: LesilUiWidget[] = [];
  const callRegex = /\bui_(column|row|stack|grid|card|glass_card|text|button|badge|chip|progress_bar|switch|spacer|gradient)\s*\(([^)]*)\)/g;
  let m: RegExpExecArray | null;
  while ((m = callRegex.exec(source)) !== null) {
    const rawKind = m[1];
    const args = m[2].split(',').map((s) => s.trim()).filter(Boolean);
    const kind = rawKind === 'progress_bar' ? 'progress' : (rawKind as LesilUiWidget['kind']);
    if (kind === 'column' || kind === 'row' || kind === 'stack') {
      widgets.push({ kind, bg: argbToCss(args[0], '#0f172a') });
    } else if (kind === 'card' || kind === 'glass_card') {
      widgets.push({ kind, bg: argbToCss(args[0], '#1e293b'), meta: parseInt(args[1] || '16', 10) || 16 });
    } else if (kind === 'text') {
      widgets.push({ kind, fg: argbToCss(args[0], '#f8fafc'), meta: parseInt(args[1] || '16', 10) || 16 });
    } else if (kind === 'button') {
      widgets.push({
        kind,
        bg: argbToCss(args[0], '#38bdf8'),
        fg: argbToCss(args[1], '#0f172a'),
        meta: parseInt(args[2] || '0', 10) || 0
      });
    } else if (kind === 'badge' || kind === 'chip') {
      widgets.push({ kind, bg: argbToCss(args[0], '#10b981'), fg: argbToCss(args[1], '#ffffff'), meta: parseInt(args[2] || '1', 10) || 0 });
    } else if (kind === 'progress') {
      widgets.push({ kind, bg: argbToCss(args[0], '#334155'), fg: argbToCss(args[1], '#38bdf8'), meta: parseInt(args[2] || '72', 10) || 72 });
    } else if (kind === 'switch') {
      widgets.push({ kind, bg: argbToCss(args[0], '#10b981'), meta: parseInt(args[1] || '1', 10) || 0 });
    } else if (kind === 'gradient') {
      widgets.push({ kind, bg: argbToCss(args[0], '#0284c7'), fg: argbToCss(args[1], '#10b981'), meta: parseInt(args[2] || '135', 10) || 135 });
    } else if (kind === 'grid') {
      widgets.push({ kind, meta: parseInt(args[0] || '4', 10) || 4 });
    } else if (kind === 'spacer') {
      widgets.push({ kind, meta: parseInt(args[0] || '8', 10) || 8 });
    }
  }
  return widgets;
}

export function isLesilSource(source: string): boolean {
  const trimmed = source.trim();
  return /\b(fn\s+\w+\s*[<(]|table\s+\w+\s*\{|enum\s+\w+\s*\{|struct\s+\w+\s*\{|region\s+\w+\s*\{|let\s+(mut\s+)?\w+\s*=|@target\s*\()/.test(trimmed);
}

interface TableDef {
  cols: string[];
  rows: Record<string, number>[];
}

interface FnDef {
  params: string[];
  body: string;
}

function evalComptime(expr: string): number {
  const m = expr.match(/^\s*(-?\d+)\s*(\*\*|[+\-*/%])\s*(-?\d+)\s*$/);
  if (!m) {
    const n = Number(expr.trim());
    if (!Number.isNaN(n)) return Math.trunc(n);
    throw new Error(`Invalid comptime expression: ${expr}`);
  }
  const a = parseInt(m[1], 10);
  const op = m[2];
  const b = parseInt(m[3], 10);
  switch (op) {
    case '+': return a + b;
    case '-': return a - b;
    case '*': return a * b;
    case '/': return b === 0 ? 0 : Math.trunc(a / b);
    case '%': return b === 0 ? 0 : a % b;
    case '**': return Math.trunc(Math.pow(a, b));
    default: return a;
  }
}

function splitTopBlocks(src: string): string {
  return src.replace(/\/\/[^\n]*/g, '');
}

export function transpileLesilToAxil(source: string, targetOs: 'windows' | 'linux' | 'android' | 'wasm' = 'windows'): string {
  const cleaned = splitTopBlocks(source);
  const linesOut: string[] = ['# Lowered from Lesil (.lesil) by lesilc 11.1.0'];

  const enums = new Map<string, string[]>();
  const enumTags = new Map<string, number>();
  const tables = new Map<string, TableDef>();
  const fns = new Map<string, FnDef>();
  let nextTag = 1;

  // 1. Parse enum definitions
  for (const m of cleaned.matchAll(/\benum\s+(\w+)\s*\{([^}]*)\}/g)) {
    const ename = m[1];
    const variants = m[2].split(/[\s,]+/).map((s) => s.trim()).filter(Boolean);
    enums.set(ename, variants);
    for (const v of variants) {
      enumTags.set(v, nextTag++);
    }
  }

  // 2. Parse table definitions
  for (const m of cleaned.matchAll(/\btable\s+(\w+)\s*\{([^}]*)\}/g)) {
    const tname = m[1];
    const cols: string[] = [];
    for (const fm of m[2].matchAll(/(\w+)\s*:\s*\w+/g)) {
      cols.push(fm[1]);
    }
    tables.set(tname, { cols, rows: [] });
  }

  // 3. Extract function definitions (balanced braces)
  const fnRegex = /\bfn\s+(\w+)\s*(?:<[^>]+>)?\s*\(([^)]*)\)(?:\s*->\s*[^\n{]+)?\s*\{/g;
  let mainBody = '';
  let fm: RegExpExecArray | null;
  while ((fm = fnRegex.exec(cleaned)) !== null) {
    const name = fm[1];
    const rawParams = fm[2].trim();
    const params = rawParams
      ? rawParams.split(',').map((p) => p.trim().split(':')[0].trim()).filter(Boolean)
      : [];
    let depth = 1;
    let i = fm.index + fm[0].length;
    const start = i;
    while (i < cleaned.length && depth > 0) {
      if (cleaned[i] === '{') depth++;
      else if (cleaned[i] === '}') depth--;
      i++;
    }
    const body = cleaned.slice(start, i - 1);
    if (name === 'main') {
      mainBody = body;
    } else {
      fns.set(name, { params, body });
    }
    fnRegex.lastIndex = i;
  }

  // Track region-allocated variables for escape checking
  const regionVars = new Set<string>();
  const env = new Map<string, number>();

  const evalSimpleExpr = (raw: string): string => {
    let e = raw.trim().replace(/;$/, '').trim();
    if (e === 'true') return '1';
    if (e === 'false') return '0';
    if (enumTags.has(e)) return String(enumTags.get(e)!);

    // comptime (...)
    const ct = e.match(/^comptime\s*\(([^)]+)\)$/);
    if (ct) return String(evalComptime(ct[1]));

    // region_alloc(N)
    if (/^region_alloc\s*\(/.test(e)) {
      return '0x580000';
    }

    // Fused SoA table pipeline: Tx |> where(...) |> [map(...)] |> sum()/count()
    const pipeMatch = e.match(/^(\w+)\s*\|>\s*(.+)$/);
    if (pipeMatch && tables.has(pipeMatch[1])) {
      const tbl = tables.get(pipeMatch[1])!;
      const stages = pipeMatch[2].split('|>').map((s) => s.trim());
      let filtered = tbl.rows.slice();
      let mapCol = tbl.cols[0];
      let mapMul = 1;
      let isCount = false;

      for (const st of stages) {
        const wm = st.match(/^where\s*\(\s*\w+\s*=>\s*\w+\.(\w+)(?:\s*(==|!=|>|<)\s*(-?\d+))?\s*\)$/);
        if (wm) {
          const col = wm[1];
          const op = wm[2] || '!=';
          const rhs = wm[3] !== undefined ? parseInt(wm[3], 10) : 0;
          filtered = filtered.filter((row) => {
            const v = row[col] ?? 0;
            if (op === '==') return v === rhs;
            if (op === '!=') return v !== rhs;
            if (op === '>') return v > rhs;
            if (op === '<') return v < rhs;
            return v !== 0;
          });
        }
        const mm = st.match(/^map\s*\(\s*\w+\s*=>\s*\w+\.(\w+)(?:\s*\*\s*(-?\d+))?\s*\)$/);
        if (mm) {
          mapCol = mm[1];
          mapMul = mm[2] !== undefined ? parseInt(mm[2], 10) : 1;
        }
        if (/^count\s*\(\s*\)$/.test(st)) isCount = true;
      }

      if (isCount) return String(filtered.length);
      const total = filtered.reduce((acc, row) => acc + (row[mapCol] ?? 0) * mapMul, 0);
      return String(total);
    }

    // Function call: fn() or fn(a, b, c, d) or fn<i64>(a, b)
    const callM = e.match(/^(\w+)(?:<[^>]+>)?\s*\(([^)]*)\)$/);
    if (callM && fns.has(callM[1])) {
      const fn = fns.get(callM[1])!;
      const args = callM[2].trim() ? callM[2].split(',').map((a) => evalSimpleExpr(a)) : [];
      const localMap = new Map<string, string>();
      fn.params.forEach((p, idx) => localMap.set(p, args[idx] ?? '0'));

      // Check early `if param == val { return expr }` arms inside function body
      const ifRetRegex = /\bif\s+(\w+)\s*(==|!=|<|>|<=|>=)\s*(-?\d+|0x[0-9a-fA-F]+|\w+)\s*\{\s*return\s+([^}\n]+)\s*\}/g;
      let irM: RegExpExecArray | null;
      while ((irM = ifRetRegex.exec(fn.body)) !== null) {
        const lhsStr = localMap.get(irM[1]) ?? irM[1];
        const rhsStr = localMap.get(irM[3]) ?? irM[3];
        const lhsN = Number(lhsStr);
        const rhsN = Number(rhsStr);
        if (!Number.isNaN(lhsN) && !Number.isNaN(rhsN)) {
          const ok =
            (irM[2] === '==' && lhsN === rhsN) ||
            (irM[2] === '!=' && lhsN !== rhsN) ||
            (irM[2] === '<' && lhsN < rhsN) ||
            (irM[2] === '>' && lhsN > rhsN) ||
            (irM[2] === '<=' && lhsN <= rhsN) ||
            (irM[2] === '>=' && lhsN >= rhsN);
          if (ok) {
            let retExpr = irM[4].trim();
            for (const [k, v] of localMap.entries()) {
              retExpr = retExpr.replace(new RegExp(`\\b${k}\\b`, 'g'), v);
            }
            return evalSimpleExpr(retExpr);
          }
        }
      }

      // Inline-evaluate simple match/return functions
      const matchM = fn.body.match(/\bmatch\s+(\w+)\s*\{([\s\S]*?)\}/);
      if (matchM) {
        const scrutVal = localMap.get(matchM[1]) ?? matchM[1];
        const arms = matchM[2].split(',').map((s) => s.trim()).filter(Boolean);
        let matchedEnum: string | null = null;
        const seen = new Set<string>();
        let selectedVal: string | null = null;

        for (const arm of arms) {
          const am = arm.match(/^(\w+)\s*=>\s*(.+)$/);
          if (!am) continue;
          const vname = am[1];
          seen.add(vname);
          for (const [en, vars] of enums.entries()) {
            if (vars.includes(vname)) matchedEnum = en;
          }
          if (String(enumTags.get(vname)) === scrutVal) {
            selectedVal = am[2].trim();
          }
        }
        if (matchedEnum) {
          const req = enums.get(matchedEnum)!;
          for (const r of req) {
            if (!seen.has(r) && !seen.has('_')) {
              throw new Error(`ExhaustivenessError: non-exhaustive match on enum ${matchedEnum} (missing ${r})`);
            }
          }
        }
        if (selectedVal !== null) return selectedVal;
      }

      // Last top-level return in function body (explicit numeric/expression return first)
      const allRets = [...fn.body.matchAll(/\breturn\s+([^\n}]+)/g)];
      if (allRets.length > 0) {
        let retExpr = allRets[allRets.length - 1][1].trim();
        for (const [k, v] of localMap.entries()) {
          retExpr = retExpr.replace(new RegExp(`\\b${k}\\b`, 'g'), v);
        }
        // If returning a local widget counter variable, count ui_* calls in the body
        if (/^[A-Za-z_]\w*$/.test(retExpr) && !localMap.has(retExpr) && !enumTags.has(retExpr)) {
          const uiCalls = fn.body.match(/\bui_(column|row|stack|grid|card|glass_card|text|button|badge|chip|progress_bar|switch|spacer|gradient|push_widget)\s*\(/g);
          if (uiCalls) return String(uiCalls.length);
        }
        return evalSimpleExpr(retExpr);
      }
    }

    // Built-in std.ui.compose helpers when called directly without defining them in the snippet
    if (callM) {
      const fnName = callM[1];
      if (fnName === 'ui_lerp_fixed' || fnName === 'ui_spring_step') {
        const a = callM[2].split(',').map((x) => Number(evalSimpleExpr(x)));
        if (a.length === 3 && a.every((n) => !Number.isNaN(n))) {
          const denom = fnName === 'ui_lerp_fixed' ? 1000 : 100;
          return String(Math.trunc(((a[1] - a[0]) * a[2]) / denom + a[0]));
        }
      }
      if (/^ui_/.test(fnName)) return '1';
      if (fnName === 'theme_m3_dark_bg') return '0xFF0F172A';
      if (fnName === 'theme_m3_dark_surface') return '0xFF1E293B';
      if (fnName === 'theme_m3_dark_primary') return '0xFF38BDF8';
      if (fnName === 'theme_m3_dark_accent') return '0xFF10B981';
    }

    // Binary expression: a op b -> Axil `a | op b`
    const binM = e.match(/^([A-Za-z0-9_]+)\s*(\*\*|[+\-*/%])\s*([A-Za-z0-9_]+)$/);
    if (binM) {
      const lhs = enumTags.has(binM[1]) ? String(enumTags.get(binM[1])!) : binM[1];
      const rhs = enumTags.has(binM[3]) ? String(enumTags.get(binM[3])!) : binM[3];
      return `${lhs} | ${binM[2]} ${rhs}`;
    }

    return e;
  };

  // 4. Lower main body statements
  const lowerBlock = (block: string, regionDepth: number) => {
    let i = 0;
    const n = block.length;
    while (i < n) {
      while (i < n && /[\s;]/.test(block[i])) i++;
      if (i >= n) break;
      const rest = block.slice(i);

      // @target("os") { ... }
      const tm = rest.match(/^@target\s*\(\s*"(\w+)"\s*\)\s*\{/);
      if (tm) {
        let d = 1;
        let j = tm[0].length;
        while (j < rest.length && d > 0) {
          if (rest[j] === '{') d++;
          else if (rest[j] === '}') d--;
          j++;
        }
        if (tm[1] === targetOs) {
          lowerBlock(rest.slice(tm[0].length, j - 1), regionDepth);
        }
        i += j;
        continue;
      }

      // region name { ... }
      const rm = rest.match(/^region\s+\w+\s*\{/);
      if (rm) {
        let d = 1;
        let j = rm[0].length;
        while (j < rest.length && d > 0) {
          if (rest[j] === '{') d++;
          else if (rest[j] === '}') d--;
          j++;
        }
        lowerBlock(rest.slice(rm[0].length, j - 1), regionDepth + 1);
        i += j;
        continue;
      }

      // axil { ... }
      const am = rest.match(/^axil\s*\{/);
      if (am) {
        let d = 1;
        let j = am[0].length;
        while (j < rest.length && d > 0) {
          if (rest[j] === '{') d++;
          else if (rest[j] === '}') d--;
          j++;
        }
        linesOut.push(rest.slice(am[0].length, j - 1).trim());
        i += j;
        continue;
      }

      // for i in start..end { ... }
      const form = rest.match(/^for\s+(\w+)\s+in\s+(\d+)\.\.(\d+)\s*\{/);
      if (form) {
        let d = 1;
        let j = form[0].length;
        while (j < rest.length && d > 0) {
          if (rest[j] === '{') d++;
          else if (rest[j] === '}') d--;
          j++;
        }
        const v = form[1];
        const innerLines: string[] = [];
        const saved = linesOut.length;
        lowerBlock(rest.slice(form[0].length, j - 1), regionDepth);
        while (linesOut.length > saved) innerLines.unshift(linesOut.pop()!);
        linesOut.push(`${form[2]} > ${v}`);
        linesOut.push(`${v} | @ [ < ${form[3]} : ${innerLines.join(' | ')} | ${v} | + 1 > ${v} ]`);
        i += j;
        continue;
      }

      // if lhs op rhs { ... } [else { ... }]
      const ifm = rest.match(/^if\s+(\w+)\s*(==|!=|<|>|<=|>=)\s*(\w+)\s*\{/);
      if (ifm) {
        let d = 1;
        let j = ifm[0].length;
        while (j < rest.length && d > 0) {
          if (rest[j] === '{') d++;
          else if (rest[j] === '}') d--;
          j++;
        }
        const thenBody = rest.slice(ifm[0].length, j - 1);
        let elseBody = '';
        const afterIf = rest.slice(j);
        const em = afterIf.match(/^\s*else\s*\{/);
        if (em) {
          let ed = 1;
          let ej = em[0].length;
          while (ej < afterIf.length && ed > 0) {
            if (afterIf[ej] === '{') ed++;
            else if (afterIf[ej] === '}') ed--;
            ej++;
          }
          elseBody = afterIf.slice(em[0].length, ej - 1);
          j += ej;
        }
        const thenLines: string[] = [];
        const saved1 = linesOut.length;
        lowerBlock(thenBody, regionDepth);
        while (linesOut.length > saved1) thenLines.unshift(linesOut.pop()!);

        const elseLines: string[] = [];
        if (elseBody) {
          const saved2 = linesOut.length;
          lowerBlock(elseBody, regionDepth);
          while (linesOut.length > saved2) elseLines.unshift(linesOut.pop()!);
        }

        linesOut.push(`0 > _if_t`);
        linesOut.push(`1 > _if_e`);
        linesOut.push(`${ifm[1]} | ? [ ${ifm[2]} ${ifm[3]} : 1 > _if_t | 0 ]`);
        linesOut.push(`_if_t | ? [ == 1 : 0 > _if_e | 0 ]`);
        linesOut.push(`_if_t | @ [ == 1 : ${thenLines.join(' | ')} | 0 > _if_t ]`);
        if (elseLines.length > 0) {
          linesOut.push(`_if_e | @ [ == 1 : ${elseLines.join(' | ')} | 0 > _if_e ]`);
        }
        i += j;
        continue;
      }

      // Single-line statement
      const nl = rest.indexOf('\n');
      const semi = rest.indexOf(';');
      let endIdx = rest.length;
      if (nl !== -1) endIdx = Math.min(endIdx, nl);
      if (semi !== -1 && !rest.slice(0, semi).includes('(')) endIdx = Math.min(endIdx, semi);
      const stmt = rest.slice(0, endIdx).trim();
      i += endIdx + 1;
      if (!stmt) continue;

      // Table push: Tx.push(10, 1) or Tx.push(amount: 10, settled: 1)
      const pushM = stmt.match(/^(\w+)\.push\s*\(([^)]*)\)$/);
      if (pushM && tables.has(pushM[1])) {
        const tbl = tables.get(pushM[1])!;
        const row: Record<string, number> = {};
        const args = pushM[2].split(',').map((s) => s.trim()).filter(Boolean);
        args.forEach((arg, idx) => {
          const kv = arg.match(/^(\w+)\s*:\s*(-?\d+)$/);
          if (kv) row[kv[1]] = parseInt(kv[2], 10);
          else if (tbl.cols[idx]) row[tbl.cols[idx]] = parseInt(arg, 10);
        });
        tbl.rows.push(row);
        continue;
      }

      // return x (check RegionEscapeError)
      const retM = stmt.match(/^return\s+(\w+)$/);
      if (retM) {
        if (regionDepth > 0 && regionVars.has(retM[1])) {
          throw new Error(`RegionEscapeError: cannot return region-allocated pointer '${retM[1]}'`);
        }
        linesOut.push(evalSimpleExpr(retM[1]));
        continue;
      }

      // print(expr) / io.print(expr)
      const prM = stmt.match(/^(?:io\.)?print\s*\((.+)\)$/);
      if (prM) {
        const lowered = evalSimpleExpr(prM[1]);
        linesOut.push(`${lowered} | $`);
        continue;
      }

      // let [mut] x = expr
      const letM = stmt.match(/^let\s+(?:mut\s+)?(\w+)\s*=\s*(.+)$/);
      if (letM) {
        if (/^region_alloc\s*\(/.test(letM[2].trim())) {
          if (regionDepth === 0) throw new Error('RegionEscapeError: region_alloc outside region block');
          regionVars.add(letM[1]);
        }
        const lowered = evalSimpleExpr(letM[2]);
        linesOut.push(`${lowered} > ${letM[1]}`);
        const nval = Number(lowered);
        if (!Number.isNaN(nval)) env.set(letM[1], nval);
        continue;
      }

      // assignment: x = expr
      const asgM = stmt.match(/^(\w+)\s*=\s*(.+)$/);
      if (asgM) {
        const lowered = evalSimpleExpr(asgM[2]);
        linesOut.push(`${lowered} > ${asgM[1]}`);
        continue;
      }
    }
  };

  if (mainBody) {
    lowerBlock(mainBody, 0);
  } else {
    // Check standalone functions for RegionEscapeError
    for (const fn of fns.values()) {
      lowerBlock(fn.body, 0);
    }
  }

  return linesOut.join('\n');
}
