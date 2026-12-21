// pdc-gpuinfo: engine module for MHGU Recomp (Windows build under Proton).
//
// AMD's FSR SDK Vulkan upscaler decides which FSR 4 model a GPU gets from the GPU family it reads through
// gdi32's D3DKMTQueryAdapterInfo (the AMD driver's private data). Under Proton there is no AMD Windows driver
// behind that call, so the family stays unknown and the SDK offers only FSR 3.1. This module answers that one
// query for amd_fidelityfx_upscaler_vk.dll with the family of the GPU RADV reports. When the real call already
// gives a family (a real AMD Windows driver), it is passed through untouched.
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

// The port's engine module ABI (MHGURecomp docs/ENGINE-MODULES.md, API 1): two exported symbols and two tables
// that only grow at the end.
#define MHGU_ENGINE_MODULE_API 1
#define MHGU_ENGINE_MODULE_EXPORT __declspec(dllexport)
typedef struct MhguHost {
    uint32_t api;
    void (*log)(const char *fmt, ...);
    bool (*setting)(const char *key, char *out, size_t out_size);
    const char *module_dir;
    const char *port_version;
} MhguHost;
typedef struct MhguEngineModule {
    const char *name;
    void (*shutdown)(void);
} MhguEngineModule;

#define TAG "[pdc-gpuinfo] "
#define LOG(...) g_host->log(TAG __VA_ARGS__)
#define UPSCALER_DLL L"amd_fidelityfx_upscaler_vk.dll"
#define FAKE_ADAPTER 0x50444301u
#define STATUS_OK 0
#define VK_TYPE_DISCRETE 2u

static const MhguHost *g_host;

// ------------------------------------------------------------------ GPU family
typedef struct { const char *codename; uint32_t family, revision; const char *model; } FamilyRule;

// RADV codenames (deviceName "... (RADV <CODENAME>)") to the family / revision AMD's provider checks accept.
// family 0x90 rev 1..0x7f or 0x96 rev 1..0x3f: FSR 4 INT8 Lite; 0x91: FSR 4 INT8; 0x96 rev 0xc0..0xcf: INT8 (Strix Halo);
// 0x8f rev 0x28..0x4f: INT8 for RDNA 2 desktop GPUs. RDNA 4 is chosen by the SDK without this query (FP8).
static const FamilyRule RULES[] = {
    {"VANGOGH", 0x90, 0x01, "FSR 4 Lite (Steam Deck)"},
    {"REMBRANDT", 0x90, 0x01, "FSR 4 Lite (RDNA 2 APU)"},
    {"MENDOCINO", 0x90, 0x01, "FSR 4 Lite (RDNA 2 APU)"},
    {"RAPHAEL", 0x90, 0x01, "FSR 4 Lite (RDNA 2 APU)"},
    {"PHOENIX", 0x96, 0x01, "FSR 4 Lite (RDNA 3 APU)"},
    {"GFX1103", 0x96, 0x01, "FSR 4 Lite (RDNA 3 APU)"},
    {"STRIX_HALO", 0x96, 0xc0, "FSR 4 INT8 (Strix Halo)"},
    {"GFX1151", 0x96, 0xc0, "FSR 4 INT8 (Strix Halo)"},
    {"STRIX", 0x96, 0x01, "FSR 4 Lite (RDNA 3.5 APU)"},
    {"GFX1150", 0x96, 0x01, "FSR 4 Lite (RDNA 3.5 APU)"},
    {"KRACKAN", 0x96, 0x01, "FSR 4 Lite (RDNA 3.5 APU)"},
    {"GFX1152", 0x96, 0x01, "FSR 4 Lite (RDNA 3.5 APU)"},
    {"NAVI31", 0x91, 0x01, "FSR 4 INT8 (RDNA 3)"},
    {"NAVI32", 0x91, 0x01, "FSR 4 INT8 (RDNA 3)"},
    {"NAVI33", 0x91, 0x01, "FSR 4 INT8 (RDNA 3)"},
    {"NAVI21", 0x8f, 0x28, "FSR 4 INT8 (RDNA 2)"},
    {"NAVI22", 0x8f, 0x28, "FSR 4 INT8 (RDNA 2)"},
    {"NAVI23", 0x8f, 0x28, "FSR 4 INT8 (RDNA 2)"},
    {"NAVI24", 0x8f, 0x28, "FSR 4 INT8 (RDNA 2)"},
};

static INIT_ONCE g_resolved = INIT_ONCE_STATIC_INIT;
static uint32_t g_family, g_revision;

typedef struct { uint32_t sType; const void *pNext; const char *app; uint32_t appv; const char *eng; uint32_t engv; uint32_t api; } VkAppInfo;
typedef struct { uint32_t sType; const void *pNext; uint32_t flags; const VkAppInfo *app; uint32_t nl; const char *const *l; uint32_t ne; const char *const *e; } VkInstInfo;
typedef struct { uint32_t api, driver, vendor, device, type; char name[256]; uint8_t rest[1024]; } VkProps;
typedef int (__stdcall *PfnCreateInstance)(const VkInstInfo *, const void *, void **);
typedef void (__stdcall *PfnDestroyInstance)(void *, const void *);
typedef int (__stdcall *PfnEnumDevices)(void *, uint32_t *, void **);
typedef void (__stdcall *PfnGetProps)(void *, VkProps *);
typedef void *(__stdcall *PfnGetInstanceProcAddr)(void *, const char *);

static bool parse_override(void) {
    const char *v = getenv("PDC_FSR4_FAMILY");  // "0x96:0x01": for trying another model by hand
    if (!v || !*v) return false;
    char *end;
    unsigned long f = strtoul(v, &end, 0), r = *end == ':' ? strtoul(end + 1, NULL, 0) : 1;
    if (!f) return false;
    g_family = (uint32_t)f, g_revision = (uint32_t)r;
    LOG("PDC_FSR4_FAMILY: family %#x revision %#x\n", g_family, g_revision);
    return true;
}

// The AMD GPU Vulkan sees, by its RADV codename. Called from the SDK's provider query, never under the loader lock;
// every thread waits for the first one to finish.
static BOOL CALLBACK resolve_once(PINIT_ONCE once, PVOID param, PVOID *ctx) {
    (void)once, (void)param, (void)ctx;
    if (parse_override()) return TRUE;
    HMODULE vk = LoadLibraryA("vulkan-1.dll");
    PfnGetInstanceProcAddr gipa = vk ? (PfnGetInstanceProcAddr)(void *)GetProcAddress(vk, "vkGetInstanceProcAddr") : NULL;
    if (!gipa) { LOG("vulkan-1.dll unavailable: family left unknown\n"); return TRUE; }
    PfnCreateInstance create = (PfnCreateInstance)gipa(NULL, "vkCreateInstance");
    VkAppInfo app = {0, NULL, "pdc-gpuinfo", 1, "pdc-gpuinfo", 1, (1u << 22)};
    VkInstInfo info = {1, NULL, 0, &app, 0, NULL, 0, NULL};
    void *inst = NULL;
    if (!create || create(&info, NULL, &inst) != 0 || !inst) { LOG("vkCreateInstance failed: family left unknown\n"); return TRUE; }
    PfnEnumDevices enumerate = (PfnEnumDevices)gipa(inst, "vkEnumeratePhysicalDevices");
    PfnGetProps props = (PfnGetProps)gipa(inst, "vkGetPhysicalDeviceProperties");
    PfnDestroyInstance destroy = (PfnDestroyInstance)gipa(inst, "vkDestroyInstance");
    void *devs[8];
    uint32_t n = 8;
    if (enumerate && props && enumerate(inst, &n, devs) >= 0) {
        // A desktop Ryzen's own graphics must not answer for the card next to them.
        VkProps p;
        bool discrete = false;
        for (uint32_t i = 0; i < n; i++) {
            memset(&p, 0, sizeof p);
            props(devs[i], &p);
            discrete |= p.type == VK_TYPE_DISCRETE;
        }
        for (uint32_t i = 0; i < n && !g_family; i++) {
            memset(&p, 0, sizeof p);
            props(devs[i], &p);
            if (p.vendor != 0x1002 || (discrete && p.type != VK_TYPE_DISCRETE)) continue;
            const char *radv = strstr(p.name, "(RADV ");
            if (!radv) { LOG("%s is not driven by RADV: left to AMD's own query\n", p.name); break; }
            for (size_t r = 0; r < sizeof RULES / sizeof *RULES; r++) {
                if (strstr(radv, RULES[r].codename)) {
                    g_family = RULES[r].family, g_revision = RULES[r].revision;
                    LOG("%s (device %#x): family %#x revision %#x, %s\n", p.name, p.device, g_family, g_revision, RULES[r].model);
                    break;
                }
            }
            if (!g_family) LOG("%s (device %#x): no FSR 4 family known for it\n", p.name, p.device);
        }
    }
    if (destroy) destroy(inst, NULL);
    return TRUE;
}

static void resolve_family(void) {
    InitOnceExecuteOnce(&g_resolved, resolve_once, NULL, NULL);
}

// ------------------------------------------------------------------ D3DKMT answers for the upscaler DLL
typedef struct { uint32_t hAdapter; uint32_t type; void *data; uint32_t size; } KmtQuery;
typedef struct { uint32_t count; struct { uint32_t hAdapter; LUID luid; uint32_t sources; BOOL moveRegions; } adapters[16]; } KmtEnum;
typedef LONG (APIENTRY *PfnKmtEnum)(KmtEnum *);
typedef LONG (APIENTRY *PfnKmtQuery)(KmtQuery *);

static PfnKmtEnum real_enum;
static PfnKmtQuery real_query;
static FARPROC (WINAPI *real_gpa)(HMODULE, LPCSTR);

// AMD's private adapter data: the provider reads the family at +0x30 and the revision at +0x34 of the first query.
static LONG APIENTRY fake_query(KmtQuery *q) {
    if (q && q->hAdapter != FAKE_ADAPTER && real_query) {
        LONG rc = real_query(q);
        if (rc >= 0 && q->type == 0 && q->data && q->size >= 0x38 && ((uint32_t *)q->data)[0x30 / 4]) return rc;
    }
    if (!q || q->type != 0 || !q->data || q->size < 0x38) return real_query && q && q->hAdapter != FAKE_ADAPTER ? real_query(q) : (LONG)0xC000000D;
    resolve_family();
    if (!g_family) return (LONG)0xC00000BB;  // (not supported: the SDK keeps FSR 3.1)
    memset(q->data, 0, q->size);
    ((uint32_t *)q->data)[0x30 / 4] = g_family;
    ((uint32_t *)q->data)[0x34 / 4] = g_revision;
    return STATUS_OK;
}

static LONG APIENTRY fake_enum(KmtEnum *e) {
    if (real_enum) {
        LONG rc = real_enum(e);
        if (rc >= 0 && e->count) return rc;
    }
    if (!e) return (LONG)0xC000000D;
    memset(e, 0, sizeof *e);
    e->count = 1;
    e->adapters[0].hAdapter = FAKE_ADAPTER;
    return STATUS_OK;
}

static FARPROC WINAPI hook_gpa(HMODULE m, LPCSTR name) {
    FARPROC real = real_gpa(m, name);
    if ((ULONG_PTR)name > 0xffff) {
        if (!strcmp(name, "D3DKMTQueryAdapterInfo")) { real_query = (PfnKmtQuery)(void *)real; return (FARPROC)(void *)fake_query; }
        if (!strcmp(name, "D3DKMTEnumAdapters")) { real_enum = (PfnKmtEnum)(void *)real; return (FARPROC)(void *)fake_enum; }
    }
    return real;
}

// ------------------------------------------------------------------ hooking the upscaler DLL's GetProcAddress import
static bool patch_iat(HMODULE mod) {
    BYTE *base = (BYTE *)mod;
    IMAGE_NT_HEADERS *nt = (IMAGE_NT_HEADERS *)(base + ((IMAGE_DOS_HEADER *)base)->e_lfanew);
    IMAGE_DATA_DIRECTORY dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dir.VirtualAddress) return false;
    for (IMAGE_IMPORT_DESCRIPTOR *d = (IMAGE_IMPORT_DESCRIPTOR *)(base + dir.VirtualAddress); d->Name; d++) {
        if (_stricmp((char *)(base + d->Name), "KERNEL32.dll")) continue;
        IMAGE_THUNK_DATA *names = (IMAGE_THUNK_DATA *)(base + (d->OriginalFirstThunk ? d->OriginalFirstThunk : d->FirstThunk));
        IMAGE_THUNK_DATA *slots = (IMAGE_THUNK_DATA *)(base + d->FirstThunk);
        for (; names->u1.AddressOfData; names++, slots++) {
            if (IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) continue;
            IMAGE_IMPORT_BY_NAME *ibn = (IMAGE_IMPORT_BY_NAME *)(base + names->u1.AddressOfData);
            if (strcmp((char *)ibn->Name, "GetProcAddress")) continue;
            DWORD old;
            if (!VirtualProtect(&slots->u1.Function, sizeof slots->u1.Function, PAGE_READWRITE, &old)) return false;
            slots->u1.Function = (ULONG_PTR)(void *)hook_gpa;
            VirtualProtect(&slots->u1.Function, sizeof slots->u1.Function, old, &old);
            return true;
        }
    }
    return false;
}

typedef struct { USHORT Length, MaximumLength; PWSTR Buffer; } UStr;
typedef struct { ULONG Flags; const UStr *FullDllName; const UStr *BaseDllName; PVOID DllBase; ULONG SizeOfImage; } DllData;
typedef VOID (CALLBACK *DllNotify)(ULONG reason, const DllData *data, PVOID ctx);
typedef LONG (NTAPI *PfnLdrRegister)(ULONG, DllNotify, PVOID, PVOID *);
typedef LONG (NTAPI *PfnLdrUnregister)(PVOID);
static PVOID g_cookie;
static PfnLdrUnregister g_unregister;

static void CALLBACK on_dll(ULONG reason, const DllData *data, PVOID ctx) {
    (void)ctx;
    if (reason != 1 || !data || !data->BaseDllName || !data->BaseDllName->Buffer) return;  // 1: loaded
    size_t chars = data->BaseDllName->Length / sizeof(WCHAR);
    if (chars != wcslen(UPSCALER_DLL) || _wcsnicmp(data->BaseDllName->Buffer, UPSCALER_DLL, chars)) return;
    if (patch_iat((HMODULE)data->DllBase)) LOG("%ls loaded: its D3DKMT GPU query is answered here when the driver can't\n", UPSCALER_DLL);
    else LOG("%ls loaded, but its GetProcAddress import was not found: nothing changed\n", UPSCALER_DLL);
}

static void module_shutdown(void) {
    if (g_cookie && g_unregister) g_unregister(g_cookie), g_cookie = NULL;
}

MHGU_ENGINE_MODULE_EXPORT const uint32_t mhgu_engine_module_api = MHGU_ENGINE_MODULE_API;

MHGU_ENGINE_MODULE_EXPORT bool mhgu_engine_module_entry(const MhguHost *host, MhguEngineModule *out) {
    g_host = host;
    real_gpa = GetProcAddress;
    // The upscaler DLL keeps calling hook_gpa until the process ends: this module must never unload before it.
    HMODULE self;
    GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN, (LPCWSTR)(void *)hook_gpa, &self);
    out->name = "GPU family for FSR 4 under Proton";
    out->shutdown = module_shutdown;
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    PfnLdrRegister reg = ntdll ? (PfnLdrRegister)(void *)GetProcAddress(ntdll, "LdrRegisterDllNotification") : NULL;
    g_unregister = ntdll ? (PfnLdrUnregister)(void *)GetProcAddress(ntdll, "LdrUnregisterDllNotification") : NULL;
    HMODULE already = GetModuleHandleW(UPSCALER_DLL);
    if (already) {
        if (!patch_iat(already)) { LOG("the upscaler DLL is already loaded and could not be hooked\n"); return false; }
        return true;
    }
    if (!reg || reg(0, on_dll, NULL, &g_cookie) < 0) { LOG("LdrRegisterDllNotification unavailable: not loaded\n"); return false; }
    LOG("waiting for %ls (port %s)\n", UPSCALER_DLL, host->port_version);
    return true;
}
