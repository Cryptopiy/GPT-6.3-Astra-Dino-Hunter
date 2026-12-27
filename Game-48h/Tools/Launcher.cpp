// Minimal Windows launcher. The staged UE executable stays at the depth expected by FPaths.
// Forward the exact original Windows argument string and return the game's real exit status.
#define WIN32_LEAN_AND_MEAN
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <string>

int WINAPI wWinMain(HINSTANCE, HINSTANCE, PWSTR args, int)
{
    wchar_t path[32768] = {};
    auto n = GetModuleFileNameW(nullptr, path, ARRAYSIZE(path));
    if (!n || n >= ARRAYSIZE(path)) return ERROR_FILENAME_EXCED_RANGE;
    std::wstring dir(path, n);
    dir.resize(dir.find_last_of(L"\\/") + 1);
    std::wstring exe = dir + L"DinoHunter\\Binaries\\Win64\\DinoHunter"
#if defined(DINO_SHIPPING)
        L"-Win64-Shipping"
#endif
        L".exe";
    std::wstring cmd = L"\"" + exe + L"\" ";
    if (args) cmd += args;
    std::wstring options = args ? args : L"";
    if (!options.empty()) CharLowerBuffW(options.data(), static_cast<DWORD>(options.size()));
    const auto has = [&](const wchar_t* key) { return options.find(key) != std::wstring::npos; };
    // A bounded offline take only renders a subset of the reserve. UE 5.8 otherwise
    // waits for thousands of unused pipeline states at process shutdown.
    if ((has(L"-record=") || has(L"-shots=") || has(L"-snap=")) && !has(L"r.psoprecaching="))
        cmd += L" -ini:Engine:[SystemSettings]:r.PSOPrecaching=0";
    if (!has(L"-localdatacachepath="))
        cmd += L" -LocalDataCachePath=\"" + dir + L"DDC\"";
    STARTUPINFOW si = {};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi = {};
    if (!CreateProcessW(exe.c_str(), cmd.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi))
        return static_cast<int>(GetLastError());
    CloseHandle(pi.hThread);
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    return static_cast<int>(code);
}
