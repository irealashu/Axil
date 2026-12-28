export interface DocExample {
  id: string;
  title: string;
  category: 'Algorithms' | 'Control Flow' | 'Systems' | 'Business Logic' | 'Finance' | 'Lesil';
  problem: string;
  description: string;
  code: string;
  expectedOutput: string;
  complexity: string;
  binaryBytes: number;
}

export const DOCUMENTATION_EXAMPLES: DocExample[] = [
  // 1. Algorithms & Mathematics
  {
    id: 'factorial',
    title: 'Factorial Accumulation',
    category: 'Algorithms',
    problem: 'Compute the factorial of a positive integer (5! = 120) using loop iteration and accumulator registers.',
    description: 'Initializes accumulator and counter in stack slots. Iterates through the @ loop aperture until counter reaches 0.',
    code: `5 > n\n1 > acc\nn | @ [ > 0 : acc | * n > acc | n | - 1 > n ]\nacc | $`,
    expectedOutput: '120\n',
    complexity: 'O(n) time · 2 stack slots',
    binaryBytes: 421
  },
  {
    id: 'fibonacci',
    title: 'Fibonacci Term Generator',
    category: 'Algorithms',
    problem: 'Calculate the 7th Fibonacci number (13) via two-pointer state transformation.',
    description: 'Maintains previous term in a and current term in b. Uses temporary store slots to shift state without variables leaking.',
    code: `0 > a\n1 > b\n6 > count\ncount | @ [ > 0 : a | + b > next | b > a | next > b | count | - 1 > count ]\nb | $`,
    expectedOutput: '13\n',
    complexity: 'O(n) time · 4 stack slots',
    binaryBytes: 472
  },
  {
    id: 'gcd',
    title: 'Euclidean GCD (Greatest Common Divisor)',
    category: 'Algorithms',
    problem: 'Find the greatest common divisor of 48 and 18 using Euclidean remainder reduction.',
    description: 'Repeatedly applies the modulo operator (%) until remainder is zero, leaving the GCD in the active stream register.',
    code: `48 > a\n18 > b\nb | @ [ > 0 : a | % b > rem | b > a | rem > b ]\na | $`,
    expectedOutput: '6\n',
    complexity: 'O(log(min(a,b))) · 3 stack slots',
    binaryBytes: 440
  },
  {
    id: 'collatz',
    title: 'Collatz Conjecture Step Discriminator',
    category: 'Algorithms',
    problem: 'Evaluate the next step in the 3n + 1 sequence for starting value 7.',
    description: 'Tests parity with modulo 2. Routes even numbers to division by 2, and odd numbers to 3n + 1 through inline sub-pipelines in the ? aperture.',
    code: `7 > n\nn | % 2 | ? [ == 0 : n | / 2 | $ | n | * 3 | + 1 | $ ]`,
    expectedOutput: '22\n',
    complexity: 'O(1) step decision',
    binaryBytes: 424
  },
  {
    id: 'power_doubler',
    title: 'Iterative Power Scaling (2^6)',
    category: 'Algorithms',
    problem: 'Compute integer powers of two by repeated multiplication in register RAX.',
    description: 'Streams multiplier operations through an iterative decrement loop, sinking the final result (64) to stdout.',
    code: `1 > res\n6 > exp\nexp | @ [ > 0 : res | * 2 > res | exp | - 1 > exp ]\nres | $`,
    expectedOutput: '64\n',
    complexity: 'O(exp) loop operations',
    binaryBytes: 396
  },
  {
    id: 'triangular_sum',
    title: 'Triangular Number Summation (1..10)',
    category: 'Algorithms',
    problem: 'Accumulate the sum of integers from 1 through 10 (55) inside a register-driven loop.',
    description: 'Decrements n from 10 to 0 while adding each term into sum, demonstrating classic accumulator reduction.',
    code: `10 > n\n0 > sum\nn | @ [ > 0 : sum | + n > sum | n | - 1 > n ]\nsum | $`,
    expectedOutput: '55\n',
    complexity: 'O(n) time · 2 stack slots',
    binaryBytes: 410
  },
  {
    id: 'digit_sum',
    title: 'Decimal Digit Sum Extractor',
    category: 'Algorithms',
    problem: 'Sum all base-10 digits of 9875 (9 + 8 + 7 + 5 = 29) using repeated modulo and division.',
    description: 'Extracts the lowest digit via % 10, adds it to total, and shifts the number right by one decimal place via / 10.',
    code: `9875 > num\n0 > total\nnum | @ [ > 0 : num | % 10 > d | total | + d > total | num | / 10 > num ]\ntotal | $`,
    expectedOutput: '29\n',
    complexity: 'O(log10 n) · 3 stack slots',
    binaryBytes: 452
  },
  {
    id: 'integer_sqrt',
    title: 'Newton-Raphson Integer Square Root',
    category: 'Algorithms',
    problem: 'Compute floor(sqrt(144)) = 12 using Newton-Raphson integer convergence.',
    description: 'Iterates x_next = (x + n / x) / 2 over 6 fixed refinement steps until the integer root converges.',
    code: `144 > n\n72 > x\n6 > steps\nsteps | @ [ > 0 : n | / x | + x | / 2 > x | steps | - 1 > steps ]\nx | $`,
    expectedOutput: '12\n',
    complexity: 'O(log log n) convergence',
    binaryBytes: 468
  },
  {
    id: 'prime_divisibility',
    title: 'Prime Divisibility Trial',
    category: 'Algorithms',
    problem: 'Verify whether integer 29 is divisible by smallest prime base 2.',
    description: 'Evaluates modulus against 2. If remainder is zero, classifies as Composite; otherwise verifies trial non-divisibility.',
    code: `29 > candidate\ncandidate | % 2 | ? [ == 0 : "Composite\\n" | "Not divisible by 2\\n" ] | $`,
    expectedOutput: 'Not divisible by 2\n',
    complexity: 'O(1) trial remainder test',
    binaryBytes: 288
  },

  // 2. Control Flow & Patterns
  {
    id: 'pattern_match_status',
    title: 'Multi-Branch Pattern Match Router',
    category: 'Control Flow',
    problem: 'Dispatch a numeric daemon status code (0=Idle, 1=Running, 2=Degraded, _=Unknown) using a pattern match table.',
    description: 'Uses Axil\'s multi-line ? [ ... ] match table with wildcard fallback _ to replace chained if/else-if statements.',
    code: `1 > status\nstatus | ? [\n  0 : "IDLE\\n"\n  1 : "RUNNING\\n"\n  2 : "DEGRADED\\n"\n  _ : "UNKNOWN\\n"\n] | $`,
    expectedOutput: 'RUNNING\n',
    complexity: 'O(k) table dispatch',
    binaryBytes: 311
  },
  {
    id: 'countdown_stream',
    title: 'Live Countdown Stream ($ Inside Loop)',
    category: 'Control Flow',
    problem: 'Emit each tick of a 3-second launch countdown directly to stdout from inside a @ loop aperture.',
    description: 'Invokes the $ sink inside the loop body before decrementing the counter, then emits the liftoff banner.',
    code: `3 > tick\ntick | @ [ > 0 : tick | $ | tick | - 1 > tick ]\n"LIFTOFF!\\n" | $`,
    expectedOutput: '3\n2\n1\nLIFTOFF!\n',
    complexity: 'O(n) streamed syscalls',
    binaryBytes: 412
  },
  {
    id: 'multi_sink_trace',
    title: 'Non-Destructive Pipeline Tracing',
    category: 'Control Flow',
    problem: 'Log intermediate stream values at every stage of a computation without breaking RAX state.',
    description: 'Because $ preserves RAX across sys_write, you can insert | $ anywhere in a pipeline to inspect live values.',
    code: `# Trace 10 -> 20 -> 25 in a single pipeline\n10 | $ | * 2 | $ | + 5 | $`,
    expectedOutput: '10\n20\n25\n',
    complexity: 'O(1) · 0 stack slots',
    binaryBytes: 330
  },
  {
    id: 'semicolon_oneliner',
    title: 'Compact Semicolon Pipeline',
    category: 'Control Flow',
    problem: 'Express multi-statement variable setup and calculation on a single line using ; separators.',
    description: 'Demonstrates EBNF statement termination with semicolons for concise shell one-liners and embedded scripts.',
    code: `12 > width; 8 > height; width | * height | $`,
    expectedOutput: '96\n',
    complexity: 'O(1) · 2 stack slots',
    binaryBytes: 348
  },
  {
    id: 'signed_negative_math',
    title: 'Signed Negative Integer Arithmetic',
    category: 'Control Flow',
    problem: 'Compute a sub-zero temperature shift from -15°C rising by 40°C and verify truncation of -7 / 2.',
    description: 'Demonstrates native signed 64-bit negative literals and x86-64 idiv truncation toward zero (-7 / 2 = -3).',
    code: `-15 | + 40 | $\n-7 | / 2 | $`,
    expectedOutput: '25\n-3\n',
    complexity: 'O(1) signed 64-bit ALU',
    binaryBytes: 356
  },

  // 3. Business Logic & Data Validation
  {
    id: 'age_tier',
    title: 'Tiered Age Classifier',
    category: 'Business Logic',
    problem: 'Validate customer age and route to appropriate admission pricing category.',
    description: 'Compares age 15 against the adulthood threshold 18. Channels string descriptors through the branching aperture into the stdout sink.',
    code: `15 | ? [ < 18 : "Under 18\\n" | "Adult\\n" ] | $`,
    expectedOutput: 'Under 18\n',
    complexity: 'O(1) single branch evaluation',
    binaryBytes: 252
  },
  {
    id: 'discount_cap',
    title: 'Retail Discount & Price Floor Guard',
    category: 'Business Logic',
    problem: 'Apply a $25 seasonal discount to a $100 cart, ensuring price never dips below a $50 minimum threshold.',
    description: 'Subtracts discount, then evaluates the discounted head against the threshold. If lower, forces minimum price.',
    code: `100 | - 25 > price\nprice | ? [ < 50 : 50 | price ] | $`,
    expectedOutput: '75\n',
    complexity: 'O(1) conditional thresholding',
    binaryBytes: 295
  },
  {
    id: 'temp_warning',
    title: 'Thermal Threshold Warning Router',
    category: 'Business Logic',
    problem: 'Monitor sensor reading (85°C) and trigger high-temperature alarm string if exceeding 75°C.',
    description: 'Streams temperature through an inequality decision aperture, emitting either normal operating status or warning string.',
    code: `85 > temp\ntemp | ? [ > 75 : "ALERT: OVERHEAT\\n" | "NORMAL\\n" ] | $`,
    expectedOutput: 'ALERT: OVERHEAT\n',
    complexity: 'O(1) sensor trip evaluation',
    binaryBytes: 280
  },
  {
    id: 'credit_approval',
    title: 'Credit Score Pre-Qualification',
    category: 'Business Logic',
    problem: 'Evaluate consumer credit score (720) against prime threshold (700) for instant loan approval.',
    description: 'Performs integer comparison and sinks outcome descriptor directly to file descriptor 1.',
    code: `720 | ? [ >= 700 : "APPROVED\\n" | "REVIEW\\n" ] | $`,
    expectedOutput: 'APPROVED\n',
    complexity: 'O(1) branch dispatch',
    binaryBytes: 260
  },
  {
    id: 'loyalty_tier',
    title: 'SaaS Customer Loyalty Tiering',
    category: 'Business Logic',
    problem: 'Map account activity points (350) against VIP status qualifier (300).',
    description: 'Channels high-volume clients into priority SLA routing with zero runtime wrapper overhead.',
    code: `350 > points\npoints | ? [ >= 300 : "GOLD TIER\\n" | "STANDARD TIER\\n" ] | $`,
    expectedOutput: 'GOLD TIER\n',
    complexity: 'O(1) status decision',
    binaryBytes: 274
  },
  {
    id: 'sla_uptime_gate',
    title: 'SLA Uptime Compliance Gate',
    category: 'Business Logic',
    problem: 'Check service uptime in basis points (9995 = 99.95%) against a 99.90% (9990 bps) enterprise SLA.',
    description: 'Uses integer basis points to avoid floating-point drift when evaluating service-level credit triggers.',
    code: `9995 > uptime_bps\nuptime_bps | ? [ >= 9990 : "SLA_MET\\n" | "CREDIT_DUE\\n" ] | $`,
    expectedOutput: 'SLA_MET\n',
    complexity: 'O(1) basis-point gate',
    binaryBytes: 276
  },

  // 4. Low-Level Systems & Kernel Interaction
  {
    id: 'direct_stdout',
    title: 'Direct Kernel Hello World',
    category: 'Systems',
    problem: 'Emit a raw UTF-8 string to standard output with zero standard C libraries or external wrappers.',
    description: 'Loads string pointer and 8-byte length prefix into RSI/RDX registers. Triggers Linux sys_write via machine instruction 0F 05.',
    code: `"Hello, World from Axil!\\n" | $`,
    expectedOutput: 'Hello, World from Axil!\n',
    complexity: 'O(1) direct Linux syscall',
    binaryBytes: 212
  },
  {
    id: 'exit_status',
    title: 'Error Code Arithmetic & Return Signaling',
    category: 'Systems',
    problem: 'Compute custom status flag (3 * 10 = 30) and emit as status telemetry.',
    description: 'Demonstrates stack storage of status codes and arithmetic chaining before sink drainage.',
    code: `10 | * 3 > status\nstatus | $`,
    expectedOutput: '30\n',
    complexity: 'O(1) register accumulator',
    binaryBytes: 265
  },
  {
    id: 'stack_slots',
    title: 'Multi-Slot Scratchpad Management',
    category: 'Systems',
    problem: 'Allocate and coordinate 3 independent local variables ([RBP - 8], [RBP - 16], [RBP - 24]).',
    description: 'Demonstrates deterministic stack slots (10 > x, 20 > y, 30 > z) and quadword retrieval.',
    code: `10 > x\n20 > y\n30 > z\nx | + y | + z | $`,
    expectedOutput: '60\n',
    complexity: '3 stack frame slots · O(1)',
    binaryBytes: 345
  },
  {
    id: 'raw_parity',
    title: 'CPU Zero-Flag & Parity Detection',
    category: 'Systems',
    problem: 'Check 64-bit integer parity via cqo and idiv remainder testing.',
    description: 'Executes signed division by 2, tests remainder against 0, and sinks parity text directly to terminal.',
    code: `17 | % 2 | ? [ == 0 : "Even\\n" | "Odd\\n" ] | $`,
    expectedOutput: 'Odd\n',
    complexity: 'O(1) hardware division',
    binaryBytes: 264
  },
  {
    id: 'bitmask_flag',
    title: 'Kernel State Flag Extraction',
    category: 'Systems',
    problem: 'Extract lowest bit of telemetry bitmask (flags = 7) to check subsystem readiness.',
    description: 'Applies modulo arithmetic to extract the least significant bit, verifying active hardware flags.',
    code: `7 > flags\nflags | % 2 > bit0\nbit0 | ? [ == 1 : "FLAG_ACTIVE\\n" | "FLAG_MUTED\\n" ] | $`,
    expectedOutput: 'FLAG_ACTIVE\n',
    complexity: 'O(1) bit remainder extraction',
    binaryBytes: 284
  },
  {
    id: 'exponential_backoff',
    title: 'Network Exponential Backoff Cap',
    category: 'Systems',
    problem: 'Compute retry delay starting at 100ms doubled across 5 retries, clamped to a 2000ms ceiling.',
    description: 'Doubles delay inside a @ loop, then clamps the final duration with a ? threshold aperture.',
    code: `100 > delay\n5 > retries\nretries | @ [ > 0 : delay | * 2 > delay | retries | - 1 > retries ]\ndelay | ? [ > 2000 : 2000 | delay ] | $`,
    expectedOutput: '2000\n',
    complexity: 'O(retries) + clamp',
    binaryBytes: 446
  },
  {
    id: 'kinematic_stop',
    title: 'Kinematic Stopping Distance',
    category: 'Systems',
    problem: 'Calculate vehicle braking distance (d = v^2 / 2a) with speed 30 m/s and deceleration 10 m/s^2.',
    description: 'Computes velocity squared (900), divides by 2 * acceleration (20), yielding stopping distance 45 meters.',
    code: `30 > velocity\nvelocity | * velocity | / 20 > stopping_dist\nstopping_dist | $`,
    expectedOutput: '45\n',
    complexity: 'O(1) quadratic kinematic pipeline',
    binaryBytes: 320
  },
  {
    id: 'ohms_law',
    title: "Ohm's Law Circuit Impedance",
    category: 'Systems',
    problem: 'Compute internal resistance of circuit with 240V supply drawing 20A current.',
    description: 'Directly routes voltage head through current division aperture to determine resistance in ohms.',
    code: `240 > voltage\n20 > current\nvoltage | / current > resistance\nresistance | $`,
    expectedOutput: '12\n',
    complexity: 'O(1) hardware division',
    binaryBytes: 305
  },

  // 5. Financial & Quantitative Computing
  {
    id: 'compound_growth',
    title: 'Compound Interest Multiplier',
    category: 'Finance',
    problem: 'Calculate growth on a $1,000 principal at 10% annual yield over 3 periods.',
    description: 'Iterates through growth periods using integer percentages, accumulating compounding value in stack memory.',
    code: `1000 > principal\n3 > years\nyears | @ [ > 0 : principal | * 110 | / 100 > principal | years | - 1 > years ]\nprincipal | $`,
    expectedOutput: '1331\n',
    complexity: 'O(years) compounding loop',
    binaryBytes: 430
  },
  {
    id: 'tax_bracket',
    title: 'Marginal Income Tax Tiering',
    category: 'Finance',
    problem: 'Determine tax assessment on $60,000 income using progressive tier comparison.',
    description: 'Evaluates taxable base against the $50,000 bracket threshold, applying either 15% standard rate or 25% upper rate via inline sub-pipelines.',
    code: `60000 > income\nincome | ? [ > 50000 : income | * 25 | / 100 | $ | income | * 15 | / 100 | $ ]`,
    expectedOutput: '15000\n',
    complexity: 'O(1) branch rate computation',
    binaryBytes: 422
  },
  {
    id: 'net_proceeds',
    title: 'Merchant Fee & Net Proceeds Deductor',
    category: 'Finance',
    problem: 'Deduct a 3% merchant processing fee plus $1 flat gateway surcharge on a $500 sale.',
    description: 'Chains multiplication, division, and subtraction operators left-to-right to compute net settlement.',
    code: `500 > gross\ngross | * 3 | / 100 | + 1 > fee\ngross | - fee > net\nnet | $`,
    expectedOutput: '484\n',
    complexity: 'O(1) pipeline settlement',
    binaryBytes: 360
  },
  {
    id: 'currency_conversion',
    title: 'Foreign Exchange Scaling',
    category: 'Finance',
    problem: 'Convert $120 USD to EUR at base rate of 0.92 EUR per USD using integer basis points.',
    description: 'Multiplies by basis factor 92 and divides by 100, preventing floating-point truncation issues in bare metal.',
    code: `120 > usd\nusd | * 92 | / 100 > eur\neur | $`,
    expectedOutput: '110\n',
    complexity: 'O(1) basis points arithmetic',
    binaryBytes: 310
  },

  // 6. v1.2 Bitwise, Shifts, Power, Unary, Interpolation & Exit Code
  {
    id: 'bitwise_flags',
    title: 'Bitwise Flag Masking & Setting (&, ||, ^)',
    category: 'Systems',
    problem: 'Combine permission bits with bitwise OR (||), toggle a bit with XOR (^), and mask the low nibble with AND (&).',
    description: 'Uses hex and binary literals with underscore separators directly inside single-instruction x86-64 bitwise ALU ops.',
    code: `0b1010 | || 0b0101 | ^ 0b0011 | & 0x0F | $`,
    expectedOutput: '12\n',
    complexity: 'O(1) · 3 ALU instructions',
    binaryBytes: 332
  },
  {
    id: 'bit_shift_packing',
    title: 'RGB Byte Packing via Bit Shifts (<<, >>)',
    category: 'Systems',
    problem: 'Shift an 8-bit red channel (0xAB) left by 8 bits, OR with green (0xCD), then extract the high byte back via right shift.',
    description: 'Compiles << and >> directly to shl rax, cl and sar rax, cl for zero-overhead protocol and pixel packing.',
    code: `0xAB | << 8 | || 0xCD > packed\npacked | >> 8 | $`,
    expectedOutput: '171\n',
    complexity: 'O(1) hardware shifts',
    binaryBytes: 344
  },
  {
    id: 'fast_exponentiation',
    title: 'Fast Binary Exponentiation (**)',
    category: 'Algorithms',
    problem: 'Compute 2^10 (1024) and 3^5 (243) using the built-in ** power operator.',
    description: 'Invokes the compiler-emitted O(log exp) pow_int x86-64 routine using squaring and bit-shift halving.',
    code: `2 | ** 10 | $\n3 | ** 5 | $`,
    expectedOutput: '1024\n243\n',
    complexity: 'O(log exp) binary power',
    binaryBytes: 396
  },
  {
    id: 'unary_transforms',
    title: 'Unary Increment, Decrement & Logical Invert',
    category: 'Control Flow',
    problem: 'Chain ++, --, logical !, and bitwise ~ unary transforms without operand boilerplate.',
    description: 'Emits single 3-byte inc rax, dec rax, not rax, and sete/movzx sequences directly on RAX.',
    code: `41 | ++ | $\n0 | ! | $\n0 | ~ | $`,
    expectedOutput: '42\n1\n-1\n',
    complexity: 'O(1) single-register ops',
    binaryBytes: 368
  },
  {
    id: 'string_interpolation',
    title: 'Compile-Time String Interpolation ({var})',
    category: 'Business Logic',
    problem: 'Format a structured telemetry banner mixing static text and integer variables without printf or libc.',
    description: 'The compiler splits "{var}" segments at compile time into static .rodata writes and print_int_raw calls.',
    code: `240 > volts\n15 > amps\nvolts | * amps > watts\n"Power = {watts}W ({volts}V x {amps}A)\\n" | $`,
    expectedOutput: 'Power = 3600W (240V x 15A)\n',
    complexity: 'Zero runtime parser',
    binaryBytes: 512
  },
  {
    id: 'custom_exit_code',
    title: 'Custom Linux Process Exit Code (!!)',
    category: 'Systems',
    problem: 'Emit a diagnostic message and immediately terminate the process with exit status 42 via the !! sink.',
    description: 'Moves RAX into RDI and invokes Linux sys_exit (60) directly via 0F 05.',
    code: `41 | ++ > status\n"Terminating with code {status}\\n" | $\nstatus | !!`,
    expectedOutput: 'Terminating with code 42\n',
    complexity: 'O(1) direct sys_exit(42)',
    binaryBytes: 428
  },
  // 6. Lesil Application Language (.lesil -> .axil -> Native)
  {
    id: 'lesil_soa_table',
    title: 'Lesil: SoA table<T> & Fused |> Pipeline',
    category: 'Lesil',
    problem: 'Filter settled transactions and sum doubled amounts with zero intermediate allocations using Structure-of-Arrays fusion.',
    description: 'Compiled by zero-Python lesilc.exe build into a single flat Axil @ loop over 32-byte-aligned .bss columns.',
    code: `table Tx {\n    amount: i64\n    settled: i64\n}\nfn main() {\n    Tx.push(10, 1)\n    Tx.push(25, 0)\n    Tx.push(40, 1)\n    Tx.push(50, 1)\n    let total = Tx |> where(t => t.settled == 1) |> map(t => t.amount * 2) |> sum()\n    let cnt = Tx |> where(t => t.settled == 1) |> count()\n    print(total)\n    print(cnt)\n}`,
    expectedOutput: '200\n3\n',
    complexity: 'Single fused @ loop · 0 heap allocs',
    binaryBytes: 2048
  },
  {
    id: 'lesil_enum_match_region',
    title: 'Lesil: Algebraic enum, Exhaustive match & region',
    category: 'Lesil',
    problem: 'Dispatch on a tagged enum with compile-time exhaustiveness checking and allocate scratch memory inside a lexical region.',
    description: 'Missing any enum variant triggers ExhaustivenessError; returning a region_alloc pointer triggers RegionEscapeError.',
    code: `enum Mode { Fast, Safe }\nfn check_mode(m: Mode) -> i64 {\n    match m {\n        Fast => 100,\n        Safe => 200,\n    }\n}\nfn main() {\n    region scratch {\n        let buf = region_alloc(64)\n        let r = check_mode(Safe)\n        print(r)\n    }\n}`,
    expectedOutput: '200\n',
    complexity: 'O(1) jump table + 1-cycle region reset',
    binaryBytes: 2048
  },
  {
    id: 'lesil_comptime_generics_target',
    title: 'Lesil: comptime, <T> Generics & @target PAL',
    category: 'Lesil',
    problem: 'Fold 2 ** 10 at compile time, call a monomorphized generic function, and branch on OS target with zero runtime overhead.',
    description: 'Compile with lesilc.exe build app.lesil -o app.exe — unused @target blocks emit zero machine instructions.',
    code: `fn add_t<T>(a: T, b: T) -> T {\n    return a + b\n}\nfn main() {\n    let k = comptime (2 ** 10)\n    let mut acc = 0\n    for i in 0..5 {\n        acc = acc + i\n    }\n    if acc == 10 {\n        acc = add_t(acc, k)\n    }\n    @target("windows") {\n        acc = acc + 7\n    }\n    print(acc)\n}`,
    expectedOutput: '1041\n',
    complexity: 'O(1) comptime fold + zero-cost @target',
    binaryBytes: 2048
  }
];
