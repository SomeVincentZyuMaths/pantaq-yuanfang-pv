"""Minimal streaming Matroska raw-NV12 carrier for frames with explicitly scheduled PTS."""
import struct

def idb(i):return i.to_bytes((i.bit_length()+7)//8,'big')
def vint(n):
    k=1
    while n>=2**(7*k)-1:k+=1
    return (n+2**(7*k)).to_bytes(k,'big')
def elt(i,b):return idb(i)+vint(len(b))+b
def num(i,v):return elt(i,idb(v))
class Writer:
    def __init__(self,pipe,W,H):
        self.pipe=pipe;head=b''.join([num(0x4286,1),num(0x42F7,1),num(0x42F2,4),num(0x42F3,8),elt(0x4282,b'matroska'),num(0x4287,4),num(0x4285,2)])
        info=num(0x2ad7b1,1000000)+elt(0x4d80,b'book')+elt(0x5741,b'book');bih=struct.pack('<IiiHH4sIiiII',40,W,H,1,12,b'NV12',W*H*3//2,0,0,0,0);tr=num(0xd7,1)+num(0x73c5,1)+num(0x83,1)+elt(0x86,b'V_MS/VFW/FOURCC')+elt(0x63a2,bih)+num(0x23e383,16666667)+elt(0xe0,num(0xb0,W)+num(0xba,H));pipe.write(elt(0x1a45dfa3,head)+idb(0x18538067)+b'\x01'+b'\xff'*7+elt(0x1549a966,info)+elt(0x1654ae6b,elt(0xae,tr)))
    def frame(self,j,pixels):
        ts=num(0xe7,round(j*1000/60));block=idb(0xa3)+vint(len(pixels)+4)+b'\x81\x00\x00\x80';self.pipe.write(idb(0x1f43b675)+vint(len(ts)+len(block)+len(pixels))+ts+block);self.pipe.write(pixels)
if __name__=='__main__':
    import sys
    with open(sys.argv[1],'wb') as f:
        w=Writer(f,64,64)
        for j,y in [(0,30),(30,150),(59,90)]:w.frame(j,bytes([y])*4096+bytes([128])*2048)
