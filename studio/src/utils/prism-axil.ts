import Prism from 'prismjs';

Prism.languages.axil = {
  comment: {
    pattern: /(^|[^\\])(?:#.*|\/\/.*)/,
    lookbehind: true,
    greedy: true
  },
  string: {
    pattern: /"(?:\\(?:\r\n|[\s\S])|[^"\\\r\n])*"/,
    greedy: true
  },
  register: /\b(?:rax|rbx|rcx|rdx|rsi|rdi|rbp|rsp|r8|r9|r10|r11|r12|r13|r14|r15|rip|flags|eax|edi|dl|cl|al)\b/i,
  keyword: /\b(?:u8|u16|u32|u64|i64|f64|syscall|mmap|mprotect|munmap|push|pop|mov|lea|sub|add|imul|cqo|idiv|cmp|jmp|je|jne|jl|jle|jg|jge|call|ret|xor|and|or|shl|sar|not|inc|dec|test|sete|movzx)\b/,
  number: {
    pattern: /(^|[\s[\]:|(+\-*/%<>&^~!])(?:-?(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|\d[\d_]*))\b/,
    lookbehind: true
  },
  operator: /==|!=|<=|>=|<<|>>|\*\*|\|\||\+\+|--|!!|[|>@?&^~!$+\-*/%<:]/,
  punctuation: /[\[\](){},;.]/
};

export default Prism;
