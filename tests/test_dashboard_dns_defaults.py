"""Check that dashboard DNS setup preserves existing resolver slots."""
from pathlib import Path
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "src/init.c").read_text()
start = source.index("static void configureDashboardDns(void)")
end = source.index("\n}", start) + 2
code = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint8_t u8;
typedef struct { uint32_t addr; } DashboardDnsAddress;
static DashboardDnsAddress servers[2];
static int writes[2];
static const char *gw;
static const DashboardDnsAddress *ps2ipc_dns_getserver(u8 slot)
{
    assert(slot < 2);
    return &servers[slot];
}
static void ps2ipc_dns_setserver(u8 slot, const DashboardDnsAddress *addr)
{
    assert(slot < 2);
    servers[slot] = *addr;
    ++writes[slot];
}
'''
code += source[start:end]
code += r'''
static void reset(const char *gateway)
{
    memset(servers, 0, sizeof(servers));
    memset(writes, 0, sizeof(writes));
    gw = gateway;
}
static void expect(unsigned slot, const unsigned char *bytes)
{
    assert(!memcmp(&servers[slot].addr, bytes, 4));
}
int main(void)
{
    const unsigned char router[] = {192, 168, 1, 1};
    const unsigned char cloudflare[] = {1, 1, 1, 1};
    const unsigned char google[] = {8, 8, 8, 8};
    const unsigned char assigned[] = {192, 168, 1, 42};
    reset("192.168.1.1");
    configureDashboardDns();
    expect(0, router);
    expect(1, cloudflare);
    assert(writes[0] == 1 && writes[1] == 1);
    configureDashboardDns();
    assert(writes[0] == 1 && writes[1] == 1);

    reset("192.168.1.1");
    memcpy(&servers[1].addr, assigned, 4);
    configureDashboardDns();
    expect(0, router);
    expect(1, assigned);
    assert(writes[0] == 1 && writes[1] == 0);

    reset("192.168.1.1");
    memcpy(&servers[0].addr, assigned, 4);
    configureDashboardDns();
    expect(0, assigned);
    assert(writes[0] == 0 && writes[1] == 0);

    reset("0.0.0.0");
    configureDashboardDns();
    expect(0, cloudflare);
    expect(1, google);
    puts("PASS: dashboard DNS initialization preserves configured resolvers");
    return 0;
}
'''
cc = shutil.which("gcc") or shutil.which("cc")
assert cc, "Host C compiler required"
with tempfile.TemporaryDirectory(prefix="dashboard-dns-") as temp:
    c = Path(temp) / "test.c"
    exe = Path(temp) / "test"
    c.write_text(code)
    subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Werror",
                    str(c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True, timeout=10)
