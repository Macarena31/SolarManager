"""Credenciales genéricas de Windows, por usuario y cuenta. Sin archivos de secretos."""
import ctypes
from ctypes import wintypes
import os


class _Credencial(ctypes.Structure):
    _fields_ = [
        ('Flags', wintypes.DWORD), ('Type', wintypes.DWORD),
        ('TargetName', wintypes.LPWSTR), ('Comment', wintypes.LPWSTR),
        ('LastWritten', wintypes.FILETIME), ('CredentialBlobSize', wintypes.DWORD),
        ('CredentialBlob', ctypes.POINTER(ctypes.c_ubyte)),
        ('Persist', wintypes.DWORD), ('AttributeCount', wintypes.DWORD),
        ('Attributes', ctypes.c_void_p), ('TargetAlias', wintypes.LPWSTR),
        ('UserName', wintypes.LPWSTR),
    ]


def _api():
    if os.name != 'nt':
        raise OSError('El Administrador de credenciales requiere Windows.')
    api = ctypes.WinDLL('Advapi32.dll', use_last_error=True)
    ptr = ctypes.POINTER(_Credencial)
    api.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ptr)]
    api.CredReadW.restype = wintypes.BOOL
    api.CredWriteW.argtypes = [ptr, wintypes.DWORD]
    api.CredWriteW.restype = wintypes.BOOL
    api.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    api.CredDeleteW.restype = wintypes.BOOL
    api.CredFree.argtypes = [ctypes.c_void_p]
    api.CredFree.restype = None
    return api


def _clave(cuenta):
    return 'SolarManager/Gmail/' + cuenta.strip().lower()


def leer(cuenta):
    api = _api()
    ptr = ctypes.POINTER(_Credencial)()
    if not api.CredReadW(_clave(cuenta), 1, 0, ctypes.byref(ptr)):
        err = ctypes.get_last_error()
        if err == 1168:  # ERROR_NOT_FOUND
            return None
        raise ctypes.WinError(err)
    try:
        cred = ptr.contents
        return ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize).decode('utf-8')
    finally:
        api.CredFree(ptr)


def guardar(cuenta, password):
    password = ''.join(password.split())
    if len(password) != 16:
        raise ValueError('Se requiere una contraseña de aplicación de 16 caracteres.')
    api = _api()
    raw = bytearray(password.encode('utf-8'))
    blob = (ctypes.c_ubyte * len(raw)).from_buffer(raw)
    cred = _Credencial()
    cred.Type = 1  # CRED_TYPE_GENERIC
    cred.TargetName = _clave(cuenta)
    cred.Comment = 'Solar Manager - contraseña de aplicación Gmail'
    cred.CredentialBlobSize = len(raw)
    cred.CredentialBlob = ctypes.cast(blob, ctypes.POINTER(ctypes.c_ubyte))
    cred.Persist = 2  # CRED_PERSIST_LOCAL_MACHINE: mismo usuario Windows, no itinerante
    cred.UserName = cuenta
    try:
        if not api.CredWriteW(ctypes.byref(cred), 0):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        ctypes.memset(blob, 0, len(raw))


def eliminar(cuenta):
    api = _api()
    if not api.CredDeleteW(_clave(cuenta), 1, 0):
        err = ctypes.get_last_error()
        if err != 1168:
            raise ctypes.WinError(err)
