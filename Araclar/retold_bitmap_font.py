"""Apply Turkish glyphs to the v7 Font02 character map and its DXT3 atlas."""
from io import BytesIO
from pathlib import Path
from struct import pack,iter_unpack,unpack_from
from PIL import Image,ImageDraw

SLOTS=dict(zip("ĞğŞşİı","ÕŤŐőÝď"))
TARGET="ĞğŞşİı"

def read_font(raw):
    count=unpack_from(">I",raw,184)[0]
    if len(raw)!=188+count*40:
        raise ValueError("Unexpected Font02 glyph map length")
    glyphs={r[0]:r[1:] for r in iter_unpack(">10i",raw[188:])}
    if len(glyphs)!=count or list(glyphs)!=sorted(glyphs):
        raise ValueError("Unexpected Font02 glyph map order")
    return glyphs

def components(atlas,glyphs):
    def extract(ch):
        x,y,w,h,*_=glyphs[ord(ch)]
        return atlas.crop((x,y,x+w,y+h))
    dot_and_i=extract("i")
    occupied=[dot_and_i.crop((0,y,dot_and_i.width,y+1)).getbbox() is not None
              for y in range(dot_and_i.height)]
    first=occupied.index(True)
    blank=occupied.index(False,first)
    lower=occupied.index(True,blank)
    dot=dot_and_i.crop((0,first,dot_and_i.width,blank))
    dot=dot.crop(dot.getbbox())
    c=extract("c")
    cedilla=extract("ç")
    _,y_base,_,h_base,_,off_base,*_=glyphs[ord("c")]
    _,y_ced,_,h_ced,_,off_ced,*_=glyphs[ord("ç")]
    edge=min(h_ced-1,off_base+h_base-off_ced-2)
    cedilla=cedilla.crop((0,edge,cedilla.width,cedilla.height))
    cedilla=cedilla.crop(cedilla.getbbox())
    return extract,dot_and_i.crop((0,lower,dot_and_i.width,dot_and_i.height)),lower,dot,cedilla

def breve(width,height):
    large=Image.new("L",(4*width,4*height))
    d=ImageDraw.Draw(large)
    d.arc((5,-(height*4)//2,width*4-5,height*4-4),0,180,fill=255,width=max(8,int(height*1.3)))
    return large.resize((width,height),Image.Resampling.LANCZOS)

def combine(base, mark, gap, above):
    result=Image.new("L",(base.width,base.height+mark.height+gap))
    x=(base.width-mark.width)//2
    if above:
        result.paste(mark,(x,0))
        result.paste(base,(0,mark.height+gap))
    else:
        result.paste(base,(0,0))
        result.paste(mark,(x,base.height+gap))
    return result

def draw_turkish(atlas,glyphs):
    extract,dotless,cut,dot,cedilla=components(atlas,glyphs)
    base_chars={"Ğ":"G","ğ":"g","Ş":"S","ş":"s","İ":"I","ı":"i"}
    shapes={
        "Ğ":(combine(extract("G"),breve(24,12),4,True),-16),
        "ğ":(combine(extract("g"),breve(22,9),3,True),-12),
        "Ş":(combine(extract("S"),cedilla,0,False),0),
        "ş":(combine(extract("s"),cedilla,0,False),0),
        "İ":(combine(extract("I"),dot,4,True),-dot.height-4),
        "ı":(dotless,cut),
    }
    touched=[]
    for proper, replaced in SLOTS.items():
        x,y,w,h,*_=glyphs.pop(ord(replaced))
        stamp,shift=shapes[proper]
        if stamp.width>w or stamp.height>h:
            raise ValueError(f"{proper} does not fit {replaced}: {stamp.size} vs {(w,h)}")
        atlas.paste(0,(x,y,x+w,y+h))
        atlas.paste(stamp,(x,y))
        _,_,_,_,xoff,yoff,advance,page,channel=glyphs[ord(base_chars[proper])]
        glyphs[ord(proper)]=(x,y,stamp.width,stamp.height,xoff,yoff+shift,advance,page,channel)
        touched.append((x,y,x+w,y+h))
    return touched

def patch_alpha_blocks(raw,atlas,areas,dds):
    result=bytearray(raw)
    levels=unpack_from("<I",raw,dds+28)[0]
    if raw[dds+84:dds+88]!=b"DXT3" or not levels:
        raise ValueError("Expected a DXT3 texture")
    offset=dds+128
    w,h=atlas.size
    for level in range(levels):
        mip=atlas if not level else atlas.resize((w,h),Image.Resampling.BOX)
        pixels=mip.load()
        stride=(w+3)//4
        blocks=set()
        scale=2**level
        for l,t,r,b in areas:
            x0=l//(scale*4)
            y0=t//(scale*4)
            x1=(max(l,r-1)//(scale*4))+1
            y1=(max(t,b-1)//(scale*4))+1
            blocks.update((x,y) for y in range(y0,y1) for x in range(x0,x1))
        for x,y in blocks:
            alpha=0
            for yy in range(4):
                for xx in range(4):
                    sample=pixels[min(x*4+xx,w-1),min(y*4+yy,h-1)]
                    alpha|=min(15,(sample+8)//17)<<(4*(4*yy+xx))
            at=offset+(stride*y+x)*16
            result[at:at+8]=alpha.to_bytes(8,"little")
        offset+=stride*((h+3)//4)*16
        w=max(1,w//2)
        h=max(1,h//2)
    if offset!=len(raw):
        raise ValueError(f"Texture range length mismatch: {offset} vs {len(raw)}")
    return bytes(result)

def preview(atlas,raw,output):
    glyphs=read_font(raw)
    lines=("Kayıt Yuvası    Çıkış","Ayarlar    OYNANIŞ","Ğğ   Şş   İı   Çç   Öö   Üü")
    sample=Image.new("RGBA",(1380,400),(17,38,42,255))
    for i,line in enumerate(lines):
        x=19
        for ch in line:
            l,t,w,h,dx,dy,advance,_,_=glyphs[ord(ch)]
            if w and h:
                stamp=Image.new("RGBA",(w,h),(247,250,248,255))
                stamp.putalpha(atlas.crop((l,t,l+w,t+h)))
                sample.alpha_composite(stamp,(x+dx,i*130+dy))
            x+=advance
    sample.convert("RGB").save(output)

def patch(raw,font):
    dds=raw.index(b"DDS ")
    original_atlas=Image.open(BytesIO(raw[dds:])).getchannel("A")
    atlas=original_atlas.copy()
    before=read_font(font)
    glyphs=before.copy()
    touched=draw_turkish(atlas,glyphs)
    updated=font[:188]+b"".join(pack(">10i",k,*glyphs[k]) for k in sorted(glyphs))
    if len(updated)!=len(font) or set(glyphs)!=set(before)-{ord(k) for k in SLOTS.values()}|{ord(k) for k in TARGET}:
        raise ValueError("Glyph map size or changed characters are unexpected")
    for k in before.keys()&glyphs.keys():
        if before[k]!=glyphs[k]:
            raise ValueError(f"Unrelated glyph changed: U+{k:04x}")
    texture=patch_alpha_blocks(raw,atlas,touched,dds)
    check=Image.open(BytesIO(texture[dds:])).getchannel("A")
    for k in before.keys()&glyphs.keys():
        x,y,w,h,*_=before[k]
        if check.crop((x,y,x+w,y+h)).tobytes()!=original_atlas.crop((x,y,x+w,y+h)).tobytes():
            raise ValueError(f"Unrelated glyph pixels changed: U+{k:04x}")
    return texture,updated,check

