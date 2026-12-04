"""Executar em uma VM Windows descartável, sem uma instalação anterior."""
import ctypes as ct
from ctypes import wintypes as wt
import os
from pathlib import Path
import subprocess
import sys
import time
import winreg

u = ct.windll.user32
k = ct.windll.kernel32
cb = ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
u.EnumWindows.argtypes = [cb, wt.LPARAM]
u.GetWindowThreadProcessId.argtypes = [wt.HWND, ct.POINTER(wt.DWORD)]
u.IsWindowVisible.argtypes = [wt.HWND]
u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ct.c_int]
u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ct.c_int]
u.EnumChildWindows.argtypes = [wt.HWND,cb,wt.LPARAM]
u.GetDlgItem.argtypes = [wt.HWND, ct.c_int]
u.GetDlgItem.restype = wt.HWND
u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
u.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM, wt.UINT, wt.UINT, ct.POINTER(ct.c_size_t)]
k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k.OpenProcess.restype = wt.HANDLE
k.CloseHandle.argtypes = [wt.HANDLE]
k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ct.POINTER(wt.DWORD)]
classes = {'FidelidadeNativaGzeroOS', 'GZeroOSPainelControle'}
def janelas():
    result = []
    @cb
    def visitar(h, _):
        if u.IsWindowVisible(h):
            pid = wt.DWORD()
            u.GetWindowThreadProcessId(h, ct.byref(pid))
            classe, titulo = ct.create_unicode_buffer(128), ct.create_unicode_buffer(500)
            u.GetClassNameW(h, classe, len(classe))
            u.GetWindowTextW(h, titulo, len(titulo))
            result.append((h, pid.value, classe.value, titulo.value))
        return True
    u.EnumWindows(visitar, 0)
    return result

def texto_dialogo(h):
    textos = []
    @cb
    def filho(control, _):
        classe = ct.create_unicode_buffer(32)
        u.GetClassNameW(control, classe, len(classe))
        if classe.value == 'Static':
            texto = ct.create_unicode_buffer(1200)
            u.SendMessageTimeoutW(control,0x000d,len(texto),ct.addressof(texto),2,1000,ct.byref(ct.c_size_t()))
            if texto.value: textos.append(texto.value)
        return True
    u.EnumChildWindows(wt.HWND(h),filho,0)
    return ' '.join(textos)

def imagem(pid):
    h = k.OpenProcess(0x1000, False, pid)
    if h:
        try:
            p = ct.create_unicode_buffer(32768)
            n = wt.DWORD(len(p))
            if k.QueryFullProcessImageNameW(h, 0, p, ct.byref(n)):
                return Path(p.value)
        finally:
            k.CloseHandle(h)

def visiveis(exe):
    return [(h,p,c) for h,p,c,_ in janelas() if c in classes and imagem(p)==exe
            and u.SendMessageTimeoutW(h, 0, 0, 0, 2, 1500, ct.byref(ct.c_size_t()))]

def instalar(setup, exe, repetir=False, reinstalar=False):
    print('Iniciando instalador interativo', flush=True)
    env = dict(os.environ, PATH=os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot'])
    p = subprocess.Popen([setup], env=env)
    confirmou=False
    observadas=set()
    limite=time.monotonic()+85
    while p.poll() is None and time.monotonic()<limite:
        for h,pid,c,t in janelas():
            if c=='#32770' and h not in observadas:
                observadas.add(h)
                print('Diálogo',p.pid,pid,t,'texto:',texto_dialogo(h),'imagem:', imagem(pid),flush=True)
            if c != '#32770' or (pid != p.pid and imagem(pid) != Path(setup)):
                continue
            if u.GetDlgItem(h,6) and u.GetDlgItem(h,7):
                if not repetir: raise RuntimeError('Instalação existente em máquina descartável')
                u.PostMessageW(u.GetDlgItem(h,6 if reinstalar else 7), 0xf5,0,0)
            elif (ok:=u.GetDlgItem(h,1) or u.GetDlgItem(h,2)) and (msg:=texto_dialogo(h)) and ('GZeroOS' in msg or 'instalação' in msg.lower()):
                print('Instalador:',msg,flush=True)
                confirmou='está aberto' in msg.lower()
                u.PostMessageW(ok,0xf5,0,0)
        time.sleep(.15)
    if p.poll() is None: print('Janelas ao expirar:',janelas(),flush=True)
    print('Código:',p.poll(),'EXE instalado:',exe.exists(),'Janelas:',visiveis(exe),flush=True)
    assert p.poll()==0 and confirmou and exe.is_file(), 'O instalador não confirmou a abertura'
    return conferir_painel(exe)

def conferir_painel(exe):
    for _ in range(80):
        v=visiveis(exe)
        if {c for _,_,c in v}==classes:
            print('Pílula e painel visíveis e responsivos, PID',v[0][1],flush=True)
            return v[0][1]
        time.sleep(.15)
    raise RuntimeError('A pílula e o painel não abriram')

def principal():
    assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted', 'Usar uma VM descartável'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as chave:
        menu=Path(os.path.expandvars(winreg.QueryValueEx(chave,'Programs')[0]))
    exe=Path(os.environ['LOCALAPPDATA'])/'Programs/maia/GzeroOS.exe'
    assert not exe.parent.exists()
    atualizar = len(sys.argv)>2
    if atualizar:
        subprocess.run([sys.argv[2],'/S'],check=True,timeout=90)
        assert exe.is_file()
    import json
    caso = os.environ.get('PERFIL', 'novo')
    perfil = Path(os.environ['APPDATA']) / 'MAIA'
    antiga = {'version':1,'profile':{'name':'Perfil sintético','role':'','goals':'','preferences':'','tools':[],'completed':True},
              'settings':{'browserEnabled':False,'screenshotEnabled':False},'memory':[],'connections':[],'ledger':[]}
    estado = json.dumps(antiga).encode()
    copias = {}
    if caso == 'incompativel':
        copias = {'state.json':b'{"version":1,','state.backup.json':b'{"version":999}'}
    elif caso == 'backup':
        copias = {'state.json':b'{','state.backup.json':estado}
    elif caso == 'com-bom':
        copias = {nome:bytes.fromhex('efbbbf')+estado for nome in ('state.json','state.backup.json')}
    if copias:
        perfil.mkdir(parents=True,exist_ok=True)
        for nome in ('budget.json','budget.backup.json'):
            copias[nome] = b'{"spentUsd":4,"reservedUsd":0,"requests":3}'
        for nome, dados in copias.items():
            (perfil/nome).write_bytes(dados)

    def conferir_dados():
        separado = perfil/'perfil-recuperacao-rust'
        if caso == 'incompativel':
            assert separado.is_dir()
            assert all((perfil/nome).read_bytes()==dados for nome,dados in copias.items())
            assert any(c=='GZeroOSPainelControle' and 'recuperação' in titulo and imagem(pid)==exe
                       for _,pid,c,titulo in janelas())
        else:
            assert not separado.exists()
            if copias:
                for nome in ('state.json','state.backup.json'):
                    assert json.loads((perfil/nome).read_bytes())['profile']==antiga['profile']
                for nome in ('budget.json','budget.backup.json'):
                    assert (perfil/nome).read_bytes()==copias[nome]

    pid=instalar(sys.argv[1],exe,atualizar,reinstalar=caso=='incompativel')
    conferir_dados()
    atalho=menu/'GzeroOS.lnk'
    assert atalho.is_file()
    os.startfile(atalho)
    time.sleep(1)
    assert conferir_painel(exe)==pid
    for h,p,c in visiveis(exe):
        if c=='FidelidadeNativaGzeroOS':u.PostMessageW(h,16,0,0)
    for _ in range(80):
        if imagem(pid)!=exe:break
        time.sleep(.1)
    assert imagem(pid)!=exe
    os.startfile(atalho)
    pid2=conferir_painel(exe)
    assert pid2!=pid
    instalar(sys.argv[1],exe,True)
    conferir_dados()
    print('Concluído: download, instalação, confirmação, reabertura e instalação repetida.')

if __name__=='__main__':principal()
