#include <windows.h>
#include <wchar.h>

// Launch the private runtime relative to this executable, including paths with spaces.
int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR args, int show) {
    wchar_t directory[32768], python[32768];
    DWORD size = GetModuleFileNameW(NULL, directory, 32768);
    if (!size || size >= 32768) return 1;
    *wcsrchr(directory, L'\\') = 0;
    if (swprintf(python, 32768, L"%ls\\runtime\\pythonw.exe", directory) < 0) return 1;
    wchar_t command[] = L"pythonw.exe -X utf8 app\\panel.py --desktop";
    STARTUPINFOW startup = { sizeof(startup) };
    PROCESS_INFORMATION process = {0};
    if (!CreateProcessW(python, command, NULL, NULL, FALSE, 0, NULL, directory, &startup, &process)) {
        MessageBoxW(NULL, L"Extract the complete Otklik folder before starting the application.", L"Otklik", MB_ICONERROR);
        return 1;
    }
    CloseHandle(process.hThread);
    WaitForSingleObject(process.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(process.hProcess, &code);
    CloseHandle(process.hProcess);
    if (code) MessageBoxW(NULL, L"Could not start Otklik. Check Microsoft Edge WebView2 Runtime or use Browser.cmd.", L"Otklik", MB_ICONERROR);
    return code;
}
