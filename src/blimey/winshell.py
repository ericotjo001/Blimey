"""Windows taskbar identity (no-ops elsewhere).

Without this, a Blimey window pinned to the taskbar becomes a pin of
pythonw.exe (Python icon). Fix, as Windows documents it:
  * the process and every window get an explicit AppUserModelID
    ("Blimey.Blimey-<label>"), plus relaunch properties (command,
    name, icon) used when the window is pinned;
  * the Blimey.lnk shortcuts made by setup carry the same AppUserModelID,
    so a pinned shortcut and the running windows share one taskbar button.
Plain ctypes COM. Functions raise on failure; callers log the reason.
Kept compatible with Python 3.6+ (setup.py imports it too)."""
import sys
import uuid

IS_WIN = sys.platform.startswith("win")

if IS_WIN:
    import ctypes
    from ctypes import POINTER, Structure, byref, c_ubyte, c_ulong, c_ushort, c_void_p, wintypes

    class GUID(Structure):
        _fields_ = [("d1", c_ulong), ("d2", c_ushort), ("d3", c_ushort), ("d4", c_ubyte * 8)]

    class PROPERTYKEY(Structure):
        _fields_ = [("fmtid", GUID), ("pid", c_ulong)]

    class PROPVARIANT(Structure):   # only VT_LPWSTR is used
        _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                    ("p", c_void_p), ("p2", c_void_p)]

    def _guid(s):
        return GUID.from_buffer_copy(uuid.UUID(s).bytes_le)

    _FMT = "{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}"   # System.AppUserModel.*
    PKEY_ID, PKEY_RELAUNCH_CMD, PKEY_RELAUNCH_ICON, PKEY_RELAUNCH_NAME = 5, 2, 3, 4
    IID_IPropertyStore = _guid("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
    IID_IPersistFile = _guid("{0000010b-0000-0000-C000-000000000046}")
    CLSID_ShellLink = _guid("{00021401-0000-0000-C000-000000000046}")
    HRESULT = ctypes.HRESULT

    def _method(ptr, index, *argtypes):
        vtbl = ctypes.cast(ptr, POINTER(POINTER(c_void_p)))[0]
        proto = ctypes.WINFUNCTYPE(HRESULT, c_void_p, *argtypes)
        fn = proto(vtbl[index])
        return lambda *a: fn(ptr, *a)

    def _release(ptr):
        if ptr:
            ctypes.WINFUNCTYPE(c_ulong, c_void_p)(
                ctypes.cast(ptr, POINTER(POINTER(c_void_p)))[0][2])(ptr)

    def _set_props(store, props):
        """props: list of (pid, str). IPropertyStore: SetValue=6, Commit=7."""
        set_value = _method(store, 6, POINTER(PROPERTYKEY), POINTER(PROPVARIANT))
        keep = []
        for pid, text in props:
            buf = ctypes.create_unicode_buffer(text)
            keep.append(buf)
            pv = PROPVARIANT(vt=31, p=ctypes.addressof(buf))   # VT_LPWSTR
            set_value(byref(PROPERTYKEY(_guid(_FMT), pid)), byref(pv))
        _method(store, 7)()


def app_id(wm_class):
    return "Blimey." + wm_class


def _co_init():
    try:
        ctypes.windll.ole32.CoInitialize(None)   # S_FALSE / RPC_E_CHANGED_MODE are fine
    except Exception:
        pass


# Each function raises on failure (callers log the reason) and is a no-op
# returning False outside Windows.
def set_process_app_id(aumid):
    if not IS_WIN:
        return False
    fn = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    fn.argtypes = [wintypes.LPCWSTR]
    fn.restype = HRESULT
    fn(aumid)
    return True


def get_process_app_id():
    if not IS_WIN:
        return None
    fn = ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID
    out = ctypes.c_wchar_p()
    fn.argtypes = [POINTER(ctypes.c_wchar_p)]
    fn.restype = HRESULT
    fn(byref(out))
    return out.value


def set_window_identity(hwnd, aumid, command, name, icon):
    """Give a top-level window its taskbar identity and relaunch info."""
    if not IS_WIN:
        return False
    _co_init()
    store = c_void_p()
    try:
        fn = ctypes.windll.shell32.SHGetPropertyStoreForWindow
        fn.argtypes = [wintypes.HWND, POINTER(GUID), POINTER(c_void_p)]
        fn.restype = HRESULT
        fn(hwnd, byref(IID_IPropertyStore), byref(store))
        # relaunch info first, the id last (Windows reads them when the id is set)
        _set_props(store, [(PKEY_RELAUNCH_CMD, command), (PKEY_RELAUNCH_NAME, name),
                           (PKEY_RELAUNCH_ICON, icon), (PKEY_ID, aumid)])
        return True
    finally:
        _release(store)


def set_shortcut_app_id(lnk_path, aumid):
    """Stamp an existing .lnk with System.AppUserModel.ID."""
    if not IS_WIN:
        return False
    _co_init()
    ole32 = ctypes.windll.ole32
    pf, store = c_void_p(), c_void_p()
    try:
        ole32.CoCreateInstance.argtypes = [POINTER(GUID), c_void_p, c_ulong, POINTER(GUID),
                                           POINTER(c_void_p)]
        ole32.CoCreateInstance.restype = HRESULT
        ole32.CoCreateInstance(byref(CLSID_ShellLink), None, 1, byref(IID_IPersistFile),
                               byref(pf))
        # IPersistFile: QueryInterface=0, Load=5, Save=6
        _method(pf, 5, wintypes.LPCWSTR, c_ulong)(str(lnk_path), 2)   # STGM_READWRITE
        _method(pf, 0, POINTER(GUID), POINTER(c_void_p))(byref(IID_IPropertyStore), byref(store))
        _set_props(store, [(PKEY_ID, aumid)])
        _method(pf, 6, wintypes.LPCWSTR, wintypes.BOOL)(str(lnk_path), True)
        return True
    finally:
        _release(store)
        _release(pf)
