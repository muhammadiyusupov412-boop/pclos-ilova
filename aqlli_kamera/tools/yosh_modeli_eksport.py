import sys, os, time, numpy as np, torch, open_clip
name, tag, out = sys.argv[1], sys.argv[2], sys.argv[3]
model, _, pre = open_clip.create_model_and_transforms(name, pretrained=tag)
model.eval(); print(pre)
tok = open_clip.get_tokenizer(name)
prompts = {'bola':['a photo of a child','a photo of a kid walking','a photo of a young boy','a photo of a young girl'],
           'kattalar':['a photo of an adult','a photo of a young adult walking','a photo of a middle-aged person','a photo of a man','a photo of a woman'],
           'keksa':['a photo of an elderly person','a photo of an old man','a photo of an old woman','a photo of a senior citizen walking']}
with torch.no_grad():
    T=[]
    for k in ('bola','kattalar','keksa'):
        e=model.encode_text(tok(prompts[k])); e=e/e.norm(dim=-1,keepdim=True); e=e.mean(0); T.append(e/e.norm())
    T=torch.stack(T); scale=model.logit_scale.exp().item()
print('dim',T.shape,'scale',scale)
class V(torch.nn.Module):
    def __init__(s,m,T,sc): super().__init__(); s.m=m; s.register_buffer('T',T); s.sc=sc
    def forward(s,x):
        f=s.m.encode_image(x); f=f/f.norm(dim=-1,keepdim=True)
        return (f@s.T.t())*s.sc
v=V(model.visual if False else model,T,scale).eval()
sz=model.visual.image_size if hasattr(model.visual,'image_size') else 384
sz = sz[0] if isinstance(sz,(tuple,list)) else sz
x=torch.randn(1,3,sz,sz)
torch.onnx.export(v,x,out,input_names=['x'],output_names=['logits'],dynamic_axes={'x':{0:'n'},'logits':{0:'n'}},opset_version=17,dynamo=False)
print('size MB',os.path.getsize(out)/1e6, 'img',sz)
