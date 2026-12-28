// pdc-fsr-loader: stands in for amd_fidelityfx_loader_vk.dll in ports that load AMD's FSR SDK directly and have no
// engine modules (Shadow of the Colossus PC, Windows build under Proton). It answers the SDK's GPU family query
// like pdc-gpuinfo does and hands every call to AMD's own loader, kept next to it as REAL_LOADER.
#include "../pdc-gpuinfo/pdc_gpuinfo.c"
#include <stdarg.h>

#define REAL_LOADER L"amd_fidelityfx_loader_vk.amd.dll"
#define FFX_ERROR 1u  // FFX_API_RETURN_ERROR

typedef uint32_t (*PfnCreate)(void **, void *, const void *);
typedef uint32_t (*PfnDestroy)(void **, const void *);
typedef uint32_t (*PfnCall)(void **, void *);

static INIT_ONCE g_loaded = INIT_ONCE_STATIC_INIT;
static HMODULE g_self;
static PfnCreate g_create;
static PfnDestroy g_destroy;
static PfnCall g_configure, g_query, g_dispatch;

// Through the Win32 handle: the port redirects its standard error to the log Panel reads.
static void log_stderr(const char *fmt, ...) {
    char line[1024];
    va_list args;
    va_start(args, fmt);
    int n = vsnprintf(line, sizeof line, fmt, args);
    va_end(args);
    if (n <= 0) return;
    DWORD written;
    WriteFile(GetStdHandle(STD_ERROR_HANDLE), line, (DWORD)(n < (int)sizeof line ? n : (int)sizeof line - 1), &written, NULL);
}

static const MhguHost HOST = {MHGU_ENGINE_MODULE_API, log_stderr, NULL, "", "ffx loader"};

static BOOL CALLBACK load_once(PINIT_ONCE once, PVOID param, PVOID *ctx) {
    (void)once, (void)param, (void)ctx;
    // Before AMD's loader: it brings in the upscaler DLL, whose import has to be hooked as it loads.
    MhguEngineModule module;
    mhgu_engine_module_entry(&HOST, &module);
    WCHAR path[MAX_PATH];
    DWORD n = GetModuleFileNameW(g_self, path, MAX_PATH);
    WCHAR *slash = n && n < MAX_PATH ? wcsrchr(path, L'\\') : NULL;
    if (!slash || (size_t)(slash + 1 - path) + wcslen(REAL_LOADER) >= MAX_PATH) { log_stderr(TAG "own folder unknown\n"); return TRUE; }
    wcscpy(slash + 1, REAL_LOADER);
    HMODULE real = LoadLibraryExW(path, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!real) { log_stderr(TAG "%ls not loaded (error %lu)\n", REAL_LOADER, GetLastError()); return TRUE; }
    g_create = (PfnCreate)(void *)GetProcAddress(real, "ffxCreateContext");
    g_destroy = (PfnDestroy)(void *)GetProcAddress(real, "ffxDestroyContext");
    g_configure = (PfnCall)(void *)GetProcAddress(real, "ffxConfigure");
    g_query = (PfnCall)(void *)GetProcAddress(real, "ffxQuery");
    g_dispatch = (PfnCall)(void *)GetProcAddress(real, "ffxDispatch");
    return TRUE;
}

static void load(void) { InitOnceExecuteOnce(&g_loaded, load_once, NULL, NULL); }

__declspec(dllexport) uint32_t ffxCreateContext(void **context, void *desc, const void *memory) {
    load();
    return g_create ? g_create(context, desc, memory) : FFX_ERROR;
}
__declspec(dllexport) uint32_t ffxDestroyContext(void **context, const void *memory) {
    load();
    return g_destroy ? g_destroy(context, memory) : FFX_ERROR;
}
__declspec(dllexport) uint32_t ffxConfigure(void **context, void *desc) {
    load();
    return g_configure ? g_configure(context, desc) : FFX_ERROR;
}
__declspec(dllexport) uint32_t ffxQuery(void **context, void *desc) {
    load();
    return g_query ? g_query(context, desc) : FFX_ERROR;
}
__declspec(dllexport) uint32_t ffxDispatch(void **context, void *desc) {
    load();
    return g_dispatch ? g_dispatch(context, desc) : FFX_ERROR;
}

BOOL WINAPI DllMain(HINSTANCE self, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) g_self = self;
    return TRUE;
}
