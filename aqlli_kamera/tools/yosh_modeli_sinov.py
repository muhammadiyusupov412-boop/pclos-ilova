import sys, os, time, numpy as np, onnxruntime as ort
root=sys.argv[1]; sys.path.insert(0,root)
from PIL import Image
from kamera.detector import Detector
det=Detector(os.path.join(root,'modellar','yolo11n_416.onnx'))
crops={}
for g in ('bola','keksa','erkak','ayol'):
    d=os.path.join(root,'tests','yosh-rasmlar',g); out=[]
    for fn in sorted(os.listdir(d)):
        img=Image.open(os.path.join(d,fn)).convert('RGB')
        for de in det.detect(img):
            if de.cls!=0 or de.box.h<60: continue
            b=de.box; ex=(b.x2-b.x1)*0.05; ey=(b.y2-b.y1)*0.05
            out.append(img.crop((max(0,b.x1-ex),max(0,b.y1-ey),min(img.width,b.x2+ex),min(img.height,b.y2+ey))))
    crops[g]=out
crops['kattalar']=crops['erkak']+crops['ayol']
def prep(c,sz):
    a=np.asarray(c.resize((sz,sz),Image.BILINEAR),np.float32)/255
    return ((a-0.5)/0.5).transpose(2,0,1)
def auc(p,n): return np.mean([(a>b)+0.5*(a==b) for a in p for b in n])
for m in sys.argv[2:]:
    s=ort.InferenceSession(m,providers=['CPUExecutionProvider']); sz=s.get_inputs()[0].shape[2] if isinstance(s.get_inputs()[0].shape[2],int) else 384
    L={g:np.concatenate([s.run(None,{'x':prep(c,sz)[None]})[0] for c in crops[g]]) for g in ('bola','kattalar','keksa')}
    so=ort.SessionOptions(); so.intra_op_num_threads=1; s1=ort.InferenceSession(m,so,providers=['CPUExecutionProvider'])
    x=prep(crops['bola'][0],sz)[None]; s1.run(None,{'x':x}); t=time.time()
    for _ in range(5): s1.run(None,{'x':x})
    print('==',os.path.basename(m),'%.0f MB'%(os.path.getsize(m)/1e6),'1-thread ms %.0f'%((time.time()-t)/5*1000))
    cm=lambda l: l[:,0]-l[:,1]; em=lambda l: l[:,2]-l[:,1]
    print('  AUC bola %.3f keksa %.3f'%(auc(cm(L['bola']),np.r_[cm(L['kattalar']),cm(L['keksa'])]), auc(em(L['keksa']),np.r_[em(L['kattalar']),em(L['bola'])])))
    np.savez(m+'.logits.npz',**L)
    # bias calibration: maximise balanced accuracy over grid
    best=None
    for bc in np.arange(-6,6.01,0.25):
        for be in np.arange(-6,6.01,0.25):
            b=np.array([bc,0,be]); acc=[ (np.argmax(L[g]+b,1)==i).mean() for i,g in enumerate(('bola','kattalar','keksa'))]
            ba=np.mean(acc)
            if best is None or ba>best[0]: best=(ba,bc,be,acc)
    print('  best balanced acc %.3f bias bola %.2f keksa %.2f per-class %s'%(best[0],best[1],best[2],np.round(best[3],2)))
