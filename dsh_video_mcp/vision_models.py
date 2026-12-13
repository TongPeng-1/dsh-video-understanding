from dsh_video_mcp import server as core
from dsh_video_mcp.server import NO_WINDOW,save
import socket,uuid,subprocess,httpx,time
def paths(k):
    root=core.ROOT/'models'
    if k=='8':
        d=root/'Qwen3-VL-8B-Instruct-GGUF'
        return d/'Qwen3VL-8B-Instruct-Q4_K_M.gguf',d/'mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf',27
    if k=='9':
        d=root/'Qwen3.5-9B-GGUF'
        return d/'Qwen3.5-9B-Q4_K_M.gguf',d/'mmproj-F16.gguf',21
    raise ValueError(k)
def launch(path,fps,k):
    MODEL,PROJECTOR,layers=paths(k)
    ROOT,FFMPEG=core.ROOT,core.FFMPEG
    executables=list((ROOT/'runtime/llama-cuda13').rglob('llama-server.exe'))
    if len(executables)!=1: raise RuntimeError('llama-server executable is unavailable')
    with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
    key=uuid.uuid4().hex
    args=[str(executables[0]),'-m',str(MODEL),'--mmproj',str(PROJECTOR),'--host','127.0.0.1','--port',str(port),'--api-key',key,'-c','4096','-np','1','-ngl',str(layers),'--fit','off','-t','6','-b','256','-ub','128','--image-min-tokens','64','--image-max-tokens','256','--video-fps',str(fps),'--video-timestamp-interval','1000','--video-ffmpeg-dir',str(FFMPEG.parent),'--no-ui','--jinja']
    if k=='9':args.extend(['--reasoning','off'])
    log=open(path/'llama.log','ab',buffering=0)
    proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=NO_WINDOW,cwd=str(executables[0].parent))
    client=httpx.Client(base_url=f'http://127.0.0.1:{port}',headers={'Authorization':f'Bearer {key}'},timeout=600,trust_env=False)
    try:
        for _ in range(240):
            if proc.poll() is not None: raise RuntimeError('Video model failed to start; inspect llama.log')
            if (path/'cancel').exists(): raise RuntimeError('Cancelled')
            try:
                if client.get('/health',timeout=1).status_code==200:
                    models=client.get('/v1/models').json();save(path/'backend-models.json',models)
                    capabilities=models.get('data',[{}])[0].get('architecture',{}).get('input_modalities',[])
                    if 'video' not in capabilities:raise RuntimeError(f'The backend does not advertise native video input: {capabilities}')
                    return proc,client,log
            except httpx.HTTPError: pass
            time.sleep(.5)
        raise RuntimeError('Timed out loading video model')
    except BaseException:
        proc.terminate(); proc.wait(timeout=20); client.close(); log.close(); raise
