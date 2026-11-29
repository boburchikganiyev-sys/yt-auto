# Original epic-ish instrumental pad (synthesized by us: royalty-free).
import numpy as np, wave, sys
SR=44100; total=int(sys.argv[2]) if len(sys.argv)>2 else 240
n=SR*total; out=np.zeros(n)
def tone(f,t0,dur,amp,harm=(1,.5,.25),attack=1.2,rel=1.5):
    s=int(t0*SR); l=int(dur*SR)
    if s>=n: return
    l=min(l,n-s); t=np.arange(l)/SR
    w=sum(a*np.sin(2*np.pi*f*(k+1)*t+0.3*k) for k,a in enumerate(harm))
    env=np.minimum(1,t/attack)*np.minimum(1,(dur-t)/rel).clip(0,1)
    out[s:s+l]+=amp*w*env
D=146.83
def f(semi): return D*2**(semi/12)
# Dm - Bb - F - C   (root semitones from D, minor triad etc.)
chords=[(0,3,7),(-4,0,3),(-7,-3,0),(-2,2,5)]
bar=8.0
for b in range(int(total/bar)+1):
    t0=b*bar; ch=chords[b%4]
    for s in ch: tone(f(s),t0,bar+1.0,0.07)
    tone(f(ch[0]-12),t0,bar+1.0,0.10,harm=(1,.3))
    for k,s in enumerate((ch[1]+12,ch[2]+12,ch[0]+24,ch[2]+12)):
        tone(f(s),t0+k*2.0+0.5,2.2,0.035,harm=(1,.2,.1),attack=0.02,rel=1.8)
out/=max(1e-9,np.max(np.abs(out)))/0.8
fd=SR*3; out[-fd:]*=np.linspace(1,0,fd)
with wave.open(sys.argv[1],"w") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((out*32767).astype(np.int16).tobytes())
