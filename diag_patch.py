#!/usr/bin/env python3
"""Apply diagnostic crash/stage tracing to the extracted Orbit Store source tree.

Used by the diag-fw1442 workflow only. It adds:
- a signal handler that writes signal, si_code, si_addr, rip/rsp/rbp and a stack
  scan to /data/orbit-store/diag.txt (and stderr) before exiting;
- stage markers in the service run loop and around the power library dlopen.
"""

import sys
from pathlib import Path

tree = Path(sys.argv[1])
main_c = tree / "backend" / "main.c"
power_c = tree / "backend" / "power.c"
service_rs = tree / "crates" / "orbit-archive" / "src" / "backend" / "service.rs"


def replace_once(path, old, new):
    text = path.read_text()
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected exactly one match, found {count} for:\n{old[:120]}")
    path.write_text(text.replace(old, new))


DIAG_C = r'''
/* ORBIT DIAG BUILD: crash report and stage markers */
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <ucontext.h>
#include <unistd.h>

int main(int argc, char **argv);

static void orbit_diag_write(const char *text, size_t length) {
    if (!length) return;
    int fd = open("/data/orbit-store/diag.txt", O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) {
        ssize_t w = write(fd, text, length);
        (void)w;
        close(fd);
    }
    ssize_t e = write(2, text, length);
    (void)e;
}

void orbit_diag_marker(const char *text) {
    char line[256];
    int n = snprintf(line, sizeof line, "marker: %s\n", text ? text : "(null)");
    if (n > 0) {
        size_t len = (size_t)n < sizeof line ? (size_t)n : sizeof line - 1;
        orbit_diag_write(line, len);
    }
}

void *orbit_diag_anchor(void) { return (void *)&orbit_diag_anchor; }

static void orbit_diag_crash(int sig, siginfo_t *info, void *voidctx) {
    ucontext_t *uc = (ucontext_t *)voidctx;
    uintptr_t rip = 0, rsp = 0, rbp = 0;
    if (uc) {
        rip = (uintptr_t)uc->uc_mcontext.mc_rip;
        rsp = (uintptr_t)uc->uc_mcontext.mc_rsp;
        rbp = (uintptr_t)uc->uc_mcontext.mc_rbp;
    }
    char line[512];
    int n = snprintf(line, sizeof line,
        "CRASH sig=%d code=%d addr=%p rip=%p rsp=%p rbp=%p anchor=%p main=%p\n",
        sig, info ? info->si_code : 0, info ? info->si_addr : (void *)0,
        (void *)rip, (void *)rsp, (void *)rbp, (void *)&orbit_diag_anchor, (void *)&main);
    if (n > 0) orbit_diag_write(line, (size_t)n < sizeof line ? (size_t)n : sizeof line);
    /* Raw signal context: kernel layout may differ from the SDK headers. */
    const uint64_t *raw = (const uint64_t *)voidctx;
    for (int row = 0; row < 16; row++) {
        int len = snprintf(line, sizeof line, "uc[%03d]:", row * 8);
        if (len < 0) break;
        for (int i = 0; i < 8; i++) {
            n = snprintf(line + len, sizeof line - (size_t)len, " %016llx",
                         (unsigned long long)raw[row * 8 + i]);
            if (n <= 0) break;
            len += n;
        }
        if (len < (int)sizeof line - 2) {
            line[len++] = '\n';
            orbit_diag_write(line, (size_t)len);
        }
    }
    /* Frame-pointer walk from the context rbp. */
    if (rbp > 0x10000 && rbp < 0x00007fffffffffffUL && (rbp & 7) == 0) {
        const uintptr_t *frame = (const uintptr_t *)rbp;
        for (int depth = 0; depth < 12; depth++) {
            uintptr_t next = frame[0];
            uintptr_t ret = frame[1];
            n = snprintf(line, sizeof line, "frame[%d] rbp=%lx ret=%lx\n", depth,
                         (unsigned long)next, (unsigned long)ret);
            if (n > 0) orbit_diag_write(line, (size_t)n);
            if (next <= (uintptr_t)frame || next > 0x00007fffffffffffUL || (next & 7) != 0) break;
            frame = (const uintptr_t *)next;
        }
    }
    _exit(128 + sig);
}

static void orbit_diag_install(void) {
    static char alt[65536];
    stack_t ss;
    ss.ss_sp = alt;
    ss.ss_size = sizeof alt;
    ss.ss_flags = 0;
    sigaltstack(&ss, NULL);
    struct sigaction sa;
    memset(&sa, 0, sizeof sa);
    sa.sa_sigaction = orbit_diag_crash;
    sa.sa_flags = SA_SIGINFO | SA_ONSTACK;
    sigemptyset(&sa.sa_mask);
    sigaction(SIGSEGV, &sa, NULL);
    sigaction(SIGBUS, &sa, NULL);
    sigaction(SIGILL, &sa, NULL);
    sigaction(SIGABRT, &sa, NULL);
    sigaction(SIGFPE, &sa, NULL);
    orbit_diag_marker("diag installed");
}
'''

replace_once(main_c, "int main(int argc, char **argv) {\n", DIAG_C + "\nint main(int argc, char **argv) {\n")
replace_once(
    main_c,
    "    signal(SIGPIPE, SIG_IGN);\n",
    "    signal(SIGPIPE, SIG_IGN);\n    orbit_diag_install();\n",
)

replace_once(
    power_c,
    "static void load_platform(void) {\n    void *module = dlopen(\"libSceSystemService.sprx\", RTLD_NOW | RTLD_LOCAL);\n",
    "extern void orbit_diag_marker(const char *text);\n\n"
    "static void load_platform(void) {\n"
    "    orbit_diag_marker(\"power: dlopen enter\");\n"
    "    void *module = dlopen(\"libSceSystemService.sprx\", RTLD_NOW | RTLD_LOCAL);\n"
    "    orbit_diag_marker(module ? \"power: dlopen ok\" : \"power: dlopen failed\");\n",
)
replace_once(
    power_c,
    "    leave_power_lock = (int (*)(void))dlsym(module, \"sceShellCoreUtilLeavePowerLockSection\");\n}\n",
    "    leave_power_lock = (int (*)(void))dlsym(module, \"sceShellCoreUtilLeavePowerLockSection\");\n"
    "    orbit_diag_marker(\"power: dlsym done\");\n}\n",
)

replace_once(
    service_rs,
    "    fn power_tick();\n",
    "    fn power_tick();\n    fn orbit_diag_marker(text: *const c_char);\n",
)
replace_once(
    service_rs,
    "fn ready(config: &ServiceConfig, code: &CStr) {\n    unsafe { orbit_service_ready() };\n",
    "fn ready(config: &ServiceConfig, code: &CStr) {\n"
    "    unsafe { orbit_diag_marker(c\"service: ready enter\".as_ptr()) };\n"
    "    unsafe { orbit_service_ready() };\n",
)
replace_once(
    service_rs,
    "fn run() {\n    trace(c\"main: ready\", 0);\n",
    "fn run() {\n    trace(c\"main: ready\", 0);\n"
    "    unsafe { orbit_diag_marker(c\"service: run loop enter\".as_ptr()) };\n",
)
replace_once(
    service_rs,
    "        unsafe {\n            libc::sleep(1);\n            power_tick()\n        };\n",
    "        unsafe {\n"
    "            orbit_diag_marker(c\"service: tick sleep\".as_ptr());\n"
    "            libc::sleep(1);\n"
    "            orbit_diag_marker(c\"service: tick power\".as_ptr());\n"
    "            power_tick();\n"
    "            orbit_diag_marker(c\"service: tick done\".as_ptr());\n"
    "        };\n",
)

print("diagnostic patch applied to", tree)
