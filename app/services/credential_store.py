from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import sys

from app.utils.validation import ValidationError

GENERIC = 1
LOCAL_MACHINE = 2
NOT_FOUND = 1168
MAX_PASSWORD_BYTES = 2560


class Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


class CredentialStore:
    available = sys.platform == "win32"

    def __init__(self):
        if not self.available:
            return
        dll = ctypes.WinDLL("Advapi32", use_last_error=True)
        self.read_credential = dll.CredReadW
        self.read_credential.argtypes = (
            wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(Credential)),
        )
        self.read_credential.restype = wintypes.BOOL
        self.write_credential = dll.CredWriteW
        self.write_credential.argtypes = (ctypes.POINTER(Credential), wintypes.DWORD)
        self.write_credential.restype = wintypes.BOOL
        self.delete_credential = dll.CredDeleteW
        self.delete_credential.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD)
        self.delete_credential.restype = wintypes.BOOL
        self.free_credential = dll.CredFree
        self.free_credential.argtypes = (ctypes.c_void_p,)
        self.free_credential.restype = None

    @staticmethod
    def target(client_key):
        return f"AccountPro/RemoteSupport/{client_key}"

    @contextmanager
    def lookup(self, client_key):
        if not self.available:
            yield None
            return
        pointer = ctypes.POINTER(Credential)()
        if not self.read_credential(self.target(client_key), GENERIC, 0, ctypes.byref(pointer)):
            if ctypes.get_last_error() == NOT_FOUND:
                yield None
                return
            raise OSError("Windows Credential Manager could not read the support password.")
        try:
            yield pointer.contents
        finally:
            self.free_credential(pointer)

    def contains(self, client_key):
        with self.lookup(client_key) as stored:
            return stored is not None

    def read(self, client_key):
        with self.lookup(client_key) as stored:
            if stored is not None:
                return ctypes.string_at(stored.CredentialBlob, stored.CredentialBlobSize).decode("utf-16-le")
        return None

    def write(self, client_key, password):
        if not self.available:
            raise ValidationError("Support passwords require Windows Credential Manager.")
        if not password:
            raise ValidationError("Enter a support password or PIN.")
        secret = password.encode("utf-16-le")
        if len(secret) > MAX_PASSWORD_BYTES:
            raise ValidationError("The support password is too long.")
        blob = (ctypes.c_ubyte * len(secret)).from_buffer_copy(secret)
        try:
            stored = Credential()
            stored.Type = GENERIC
            stored.TargetName = self.target(client_key)
            stored.CredentialBlobSize = len(secret)
            stored.CredentialBlob = blob
            stored.Persist = LOCAL_MACHINE
            stored.UserName = "AccountPro"
            if not self.write_credential(ctypes.byref(stored), 0):
                raise OSError("Windows Credential Manager could not save the support password.")
        finally:
            ctypes.memset(blob, 0, len(secret))

    def delete(self, client_key):
        if self.available and not self.delete_credential(self.target(client_key), GENERIC, 0):
            if ctypes.get_last_error() != NOT_FOUND:
                raise OSError("Windows Credential Manager could not remove the support password.")
