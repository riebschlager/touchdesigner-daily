"""TouchDesigner strand / shape-fill network, adapted from supplied ssjyWc passes.

INSTALL: paste this entire script into a Text DAT inside /project1 and Run Script.
Repairs existing noodle_shape_fill components in that network, preserving settings;
otherwise creates a new Base COMP. No operators are deleted. Save your .toe after.
Revision 2: persistent buffer reset stamps; no frame-zero initialization dependency.
Target: TouchDesigner 2023.10000+ / 2025, Python 3, GLSL pixel shaders.
All GLSL is embedded. No packages, downloads, or external source files required.
Original shader: https://www.shadertoy.com/view/ssjyWc
Original authorship/license: retain the original author's terms for distribution.

Adaptation differences and operation are documented in the created README DAT.
"""

COMMON = r'''
uniform vec4 uClock;    // search phase, running, integration scale, reset generation
uniform vec4 uSim;      // particle count, rest spacing, neighbor reach, spring strength
uniform vec4 uMotion;   // repulsion, damping, max force, velocity scale
uniform vec4 uSmooth;   // velocity smoothing, position smoothing, mask attraction, blur sigma
uniform vec4 uLine;     // radius, feather, history, unused
uniform vec4 uShape;    // mode, scale, rotation radians, invert
uniform vec4 uCenter;   // center x/y in UV, external mask uses alpha, unused
uniform vec4 uInk;
uniform vec4 uPaper;
uniform vec4 uView;     // mode, transparent, unused, unused

#define R (uTDOutputInfo.res.zw)
int stepIndex() { return int(uClock.x + 0.5); }
// Reserve the very last texel for a persistent buffer initialization stamp.
int countPoints() { return clamp(int(uSim.x), 8, int(R.x * R.y)-1); }
bool isHeader(ivec2 p) { return all(equal(p,ivec2(R)-1)); }
vec4 headerValue() { return vec4(uClock.w,float(countPoints()),0,0); }
bool stateReady(sampler2D state) {
    ivec2 size=textureSize(state,0);
    if (any(notEqual(size,ivec2(R)))) return false;
    vec4 tag=texelFetch(state,size-1,0);
    return tag.x==uClock.w && tag.y==float(countPoints()) && uClock.w>0.0;
}
int wrapID(int id) { int n=countPoints(); return ((id % n) + n) % n; }
ivec2 idPixel(int id) { id=wrapID(id); return ivec2(id % int(R.x), id / int(R.x)); }
vec4 pointAt(int id) { return texelFetch(sTD2DInputs[0],idPixel(id),0); }
vec4 initialPoint(int id) {
    float angle=6.28318530718*float(id)/float(countPoints());
    return vec4(0.5*R+0.25*R.y*cos(angle+vec2(0,1.57)),0,0);
}
ivec2 bounded(ivec2 p) { return clamp(p,ivec2(0),ivec2(R)-1); }
float gauss(float x, float sigma) {
    sigma=max(sigma,0.25);
    return 0.3989422804*exp(-0.5*x*x/(sigma*sigma))/sigma;
}
float segmentDistance(vec2 p, vec2 a, vec2 b) {
    vec2 v=b-a;
    float t=clamp(dot(p-a,v)/max(dot(v,v),1e-8),0.0,1.0);
    return length(p-a-t*v);
}
layout(location=0) out vec4 fragColor;
'''

MASK = r'''
void main() {
    vec2 U=gl_FragCoord.xy;
    vec2 p=(U-uCenter.xy*R)/max(uShape.y,0.01);
    float c=cos(uShape.z), s=sin(uShape.z);
    p=mat2(c,-s,s,c)*p;
    float m=0.0;
    int mode=int(uShape.x+0.5);
    if (mode==0) {
        // Original heart construction, with movable center / scale / rotation.
        p.y-=10.0*clamp(sqrt(abs(p.x)),0.1,1000.0);
        p.x*=0.8;
        m=1.0-smoothstep(0.35*R.y-1.0,0.35*R.y+1.0,length(p));
    } else if (mode==1) {
        m=1.0-smoothstep(0.30*R.y-1.0,0.30*R.y+1.0,length(p));
    } else if (mode==2) {
        vec2 d=abs(p)-vec2(0.33*R.y,0.25*R.y);
        m=1.0-smoothstep(-1.0,1.0,max(d.x,d.y));
    } else {
        vec2 uv=p/R+0.5;
        vec4 col=texture(sTD2DInputs[0],clamp(uv,vec2(0),vec2(1)));
        m=uCenter.z>0.5 ? col.a : dot(col.rgb,vec3(0.2126,0.7152,0.0722));
        if (any(lessThan(uv,vec2(0))) || any(greaterThan(uv,vec2(1)))) m=0.0;
    }
    m=clamp(m,0.0,1.0);
    if (uShape.w>0.5) m=1.0-m;
    fragColor=TDOutputSwizzle(vec4(m,m,m,1.0));
}
'''

PASS_A = r'''
// Inputs: A previous, D previous. Position and velocity are PIXEL units.
float density(vec2 p) {
    // Manual bilinear lookup: ID samplers elsewhere must stay nearest-filtered.
    vec2 a=p-0.5, f=fract(a);
    ivec2 q=ivec2(floor(a));
    float b00=texelFetch(sTD2DInputs[1],bounded(q),0).w;
    float b10=texelFetch(sTD2DInputs[1],bounded(q+ivec2(1,0)),0).w;
    float b01=texelFetch(sTD2DInputs[1],bounded(q+ivec2(0,1)),0).w;
    float b11=texelFetch(sTD2DInputs[1],bounded(q+ivec2(1,1)),0).w;
    return mix(mix(b00,b10,f.x),mix(b01,b11,f.x),f.y);
}
void main() {
    ivec2 pixel=ivec2(gl_FragCoord.xy);
    int id=pixel.x+pixel.y*int(R.x), n=countPoints();
    if (isHeader(pixel)) { fragColor=TDOutputSwizzle(headerValue()); return; }
    if (id>=n) { fragColor=TDOutputSwizzle(vec4(R+float(id),0,0)); return; }
    // Initialization is acknowledged by the actual feedback texture, rather
    // than by a CPU frame counter which can advance while this TOP is uncooked.
    if (!stateReady(sTD2DInputs[0])) {
        fragColor=TDOutputSwizzle(initialPoint(id)); return;
    }
    vec4 Q=texelFetch(sTD2DInputs[0],pixel,0);
    if (uClock.y<0.5) { fragColor=TDOutputSwizzle(Q); return; }
    vec2 f=vec2(0);
    int reach=clamp(int(uSim.z),1,40);
    for (int j=-40;j<=40;++j) {
        if (j==0 || abs(j)>reach) continue;
        vec2 r=pointAt(id+j).xy-Q.xy;
        float len=length(r);
        float safeRoot=clamp(sqrt(abs(len)),0.1,1000.0);
        float weight=gauss(float(j),10.0)+2.0*gauss(float(j),5.0);
        f+=uSim.w*r/safeRoot*(len-abs(float(j))*uSim.y)*weight;
    }
    for (int x=-2;x<=2;++x)
    for (int y=-2;y<=2;++y) {
        vec2 off=vec2(x,y);
        f-=uMotion.x*density(Q.xy+off)*off;
    }
    float flen=length(f), forceLimit=max(uMotion.z,0.001);
    if (flen>forceLimit) f*=forceLimit/max(flen,1e-8);
    float dt=clamp(uClock.z,0.01,1.0);
    Q.zw+=dt*(f-uMotion.y*Q.zw);
    Q.xy+=dt*(f+uMotion.w*Q.zw*inversesqrt(1.0+dot(Q.zw,Q.zw)));
    vec4 mid=0.5*(pointAt(id-1)+pointAt(id+1));
    Q.zw=mix(Q.zw,mid.zw,clamp(uSmooth.x*dt,0.0,1.0));
    Q.xy=mix(Q.xy,mid.xy,clamp(uSmooth.y*dt,0.0,1.0));
    if (Q.x>R.x) { Q.y=0.5*R.y; Q.z=-10.0; }
    if (Q.x<0.0) { Q.y=0.5*R.y; Q.z=10.0; }
    // Prevent escaped points / NaNs from poisoning the feedback textures.
    Q.xy=clamp(Q.xy,-R,2.0*R);
    if (any(isnan(Q)) || any(isinf(Q))) Q=initialPoint(id);
    fragColor=TDOutputSwizzle(Q);
}
'''

PASS_B = r'''
// Inputs: A current, B previous, target mask.
vec4 previous(ivec2 p) {
    p=bounded(p);
    // Do not interpret the metadata texel as a nearest-point ID.
    if (isHeader(p)) p.x=max(0,p.x-1);
    return texelFetch(sTD2DInputs[1],p,0);
}
void testID(vec2 p, inout int best, int candidate) {
    candidate=wrapID(candidate);
    vec2 a=pointAt(candidate).xy-p, b=pointAt(best).xy-p;
    if (dot(a,a)<dot(b,b)) best=candidate;
}
void main() {
    ivec2 pixel=ivec2(gl_FragCoord.xy);
    vec2 U=gl_FragCoord.xy;
    if (isHeader(pixel)) { fragColor=TDOutputSwizzle(headerValue()); return; }
    bool ready=stateReady(sTD2DInputs[1]);
    vec4 Q=ready ? previous(pixel) : vec4(0);
    if (uClock.y<0.5 && ready) { fragColor=TDOutputSwizzle(Q); return; }
    int seed=wrapID(pixel.x+pixel.y*int(R.x));
    int best=seed, jump=seed;
    if (!ready) {
        // The reset seed is a ring. Seed its nearest IDs analytically so the
        // whole strand is visible immediately, without waiting for propagation.
        vec2 delta=U-0.5*R;
        float angle=atan(-delta.y,delta.x);
        best=wrapID(int(floor(fract(angle/6.28318530718)*float(countPoints())+0.5)));
        testID(U,best,best-1); testID(U,best,best+1);
        jump=best;
    } else {
        best=wrapID(int(Q.x)); jump=wrapID(int(Q.y));
        for (int x=-1;x<=1;++x)
        for (int y=-1;y<=1;++y) testID(U,best,int(previous(pixel+ivec2(x,y)).x));
        testID(U,best,best-3); testID(U,best,best+3);
        testID(U,best,best-7); testID(U,best,best+7);
        int phase=stepIndex()%12;
        if (phase==0) jump=seed;
        else {
            int k=int(exp2(float(11-phase)));
            testID(U,jump,int(previous(pixel+ivec2(0,k)).y));
            testID(U,jump,int(previous(pixel+ivec2(k,0)).y));
            testID(U,jump,int(previous(pixel-ivec2(0,k)).y));
            testID(U,jump,int(previous(pixel-ivec2(k,0)).y));
        }
        testID(U,best,jump);
    }
    vec2 a=pointAt(best).xy;
    float dist=min(segmentDistance(U,a,pointAt(best+1).xy),
                   segmentDistance(U,a,pointAt(best-1).xy));
    float radius=max(uLine.x,0.05), feather=max(uLine.y,0.01);
    float cover=1.0-smoothstep(max(radius-feather,0.0),radius,dist);
    float mask=texelFetch(sTD2DInputs[2],pixel,0).r;
    fragColor=TDOutputSwizzle(vec4(float(best),float(jump),cover,
                                  cover-uSmooth.z*mask));
}
'''

PASS_C = r'''
// Input: B current. Gaussian blur in X of the signed density / target field.
void main() {
    ivec2 p=ivec2(gl_FragCoord.xy);
    float sum=0.0, weights=0.0;
    float sigma=max(uSmooth.w,0.25);
    int radius=min(60,int(ceil(3.0*sigma)));
    for (int x=-60;x<=60;++x) {
        if (abs(x)>radius) continue;
        float w=gauss(float(x),sigma);
        sum+=w*texelFetch(sTD2DInputs[0],bounded(p+ivec2(x,0)),0).w;
        weights+=w;
    }
    fragColor=TDOutputSwizzle(vec4(sum/max(weights,1e-8)));
}
'''

PASS_D = r'''
// Inputs: C current, D previous. Gaussian blur in Y, then temporal smoothing.
void main() {
    ivec2 p=ivec2(gl_FragCoord.xy);
    if (isHeader(p)) { fragColor=TDOutputSwizzle(headerValue()); return; }
    bool ready=stateReady(sTD2DInputs[1]);
    vec4 old=ready ? texelFetch(sTD2DInputs[1],p,0) : vec4(0);
    if (uClock.y<0.5 && ready) { fragColor=TDOutputSwizzle(old); return; }
    float sum=0.0, weights=0.0;
    float sigma=max(uSmooth.w,0.25);
    int radius=min(60,int(ceil(3.0*sigma)));
    for (int y=-60;y<=60;++y) {
        if (abs(y)>radius) continue;
        float w=gauss(float(y),sigma);
        sum+=w*texelFetch(sTD2DInputs[0],bounded(p+ivec2(0,y)),0).w;
        weights+=w;
    }
    vec4 Q=vec4(sum/max(weights,1e-8));
    if (ready) Q=mix(Q,old,clamp(uLine.z,0.0,0.98));
    fragColor=TDOutputSwizzle(Q);
}
'''

IMAGE = r'''
// Inputs: B current, D current, mask, A current. All passes stay connected.
void main() {
    ivec2 p=ivec2(gl_FragCoord.xy);
    vec4 B=texelFetch(sTD2DInputs[0],p,0);
    float mask=texelFetch(sTD2DInputs[2],p,0).r;
    float density=texelFetch(sTD2DInputs[1],p,0).w;
    int mode=int(uView.x+0.5);
    float cover=clamp(B.z,0.0,1.0);
    vec4 Q=vec4(mix(uPaper.rgb,uInk.rgb,cover),1.0);
    if (uView.y>0.5) Q=vec4(uInk.rgb*cover,cover); // premultiplied alpha
    if (mode==1) Q=vec4(vec3(mask),1);
    if (mode==2) Q=vec4(vec3(clamp(0.5+2.0*density,0.0,1.0)),1);
    if (mode==3) {
        int id=wrapID(int(B.x));
        vec2 velocity=texelFetch(sTD2DInputs[3],idPixel(id),0).zw;
        Q=vec4(cover*vec3(0.5+0.2*velocity.x,0.5+0.2*velocity.y,0.8),1);
    }
    fragColor=TDOutputSwizzle(Q);
}
'''

README = '''STRAND / SHAPE FILL — TouchDesigner adaptation
Source: https://www.shadertoy.com/view/ssjyWc
The original author and license were not included in the uploaded files.
Keep the original author's attribution / licensing terms when sharing this work.

QUICK START
Select this Base COMP, press P and use its custom parameter pages.
Keep the timeline playing. Allow 30–90 seconds for the strand to fold and fill.
Output: out1. Save your .toe, or right-click the Base and Save Component .tox.
Revision 2 repairs existing components without changing their parameter settings.

PAGES
Simulation: run/pause, reset, resolution, count and slower integration.
Strand: neighbor coupling, rest spacing, repulsion, damping, smoothing.
Target: heart / circle / rectangle / external TOP; position, size, rotation,
  attraction, invert, and luminance/alpha selection for external inputs.
Look: width, feather, colors, transparent output and diagnostic views.

EXTERNAL MASK
Set Shape to External TOP; drag a TOP onto Mask TOP. White attracts the strand.
Text TOPs, silhouettes, animated videos or GIF alpha can be used. External Mask
Alpha off uses luminance; on uses the alpha channel. Opaque videos have all-white
alpha. External input is stretched into the simulation dimensions at scale 1.
For uncropped external input, set Center Y to 0.5 (heart default is 0.4).
Changing a mask changes a force field; the strand takes time to follow it.
This is a soft attraction, not a hard clip or guaranteed boundary constraint.
Use a separate Multiply TOP with the mask if you need a strictly clipped image.
Do not feed out1 or any downstream TOP back into Mask TOP (cook dependency loop).

BUFFER MAP (inferred from the supplied macros / pass dependencies)
A previous + D previous -> A positions / velocities
A current + B previous + mask -> B nearest IDs / line coverage / signed density
B current -> C horizontal blur
C current + D previous -> D vertical blur / temporal history
B + D + mask + A current -> image -> out1
Feedback nodes store A, B and D. Every simulation buffer is RGBA32 float.
The last texel of A, B and D stores a reset generation / point-count stamp.
Reset changes the requested generation. Each buffer initializes whenever its
stored stamp does not match, even if the frame counter has already advanced.
Feedback reset pulses are deliberately not used. The point capacity is width
times height minus one. Metadata has zero density / coverage and is excluded
from nearest-ID lookups. The reset ring is visible on the first actual cook.
Nearest sampling protects point IDs; A manually interpolates its density lookup.
The image pass depends on D so its feedback is advanced even in Lines view.

DEFAULTS / DIFFERENCES FROM UPLOADED GLSL
640x480, 6144 points (= original 2% of pixels), original heart and force defaults.
Original GLSL's undefined reverse smoothstep is replaced with 1-smoothstep.
Guarded zero-length segments, safe sqrt and finite-state fallback prevent NaNs.
All strand indices wrap around the closed chain, including smoothing neighbors.
Nearest-point search candidates wrap into the active point range.
Blur kernels are normalized and adapt to sigma, capped at a 60-pixel radius.
Mask edges are antialiased. Default opaque output; optional premultiplied alpha.
Point count, resolution, rest spacing and neighbor reach automatically reset.
Changing color/width/mask/forces updates live. Width also changes density feedback,
as it does in the original shader. This is a frame-based solver: frame rate affects
wall-clock speed. Integration Scale slows motion; it is not a time-accurate solver.
The original keyboard texture is replaced by the Reset pulse.

PERFORMANCE / TROUBLESHOOTING
Start at 640x480; upscale only the rendered result if necessary. B, C and D operate
at every pixel. Higher resolution changes the pixel-based physics and blur scale.
Use lower particle count, neighbor reach or blur sigma to reduce GPU work.
Keep intermediate data textures at RGBA32 float; IDs are not color images.
Resolution and particle count are constrained to fit the simulation texture.
Each GLSL has a matching Info DAT with compiler messages.
If the network fails, send the Textport error and relevant *_info contents.

VALIDATION LIMIT
Shader compilation / headless simulation can be checked outside TouchDesigner;
the complete component must still be verified in your actual TD build.
Original files are preserved in the source_* DATs for comparison.
'''

CLOCK_CODE = '''
def onStart():
    parent().store('pendingReset', True)
    return

def onFrameStart(frame):
    c=parent()
    if c.fetch('pendingReset', True):
        generation=(int(c.fetch('generation',0))%1000000)+1
        c.store('generation',generation)
        c.store('step', 0)
        c.store('pendingReset', False)
    elif c.par.Run.eval():
        c.store('step', c.fetch('step',0)+1)
    return
'''

PARAM_CODE = '''
def onPulse(par):
    if par.name=='Reset': parent().store('pendingReset',True)
    return

def onValueChange(par,prev):
    if par.name in ('Width','Height','Pointcount','Restspacing','Neighbors'):
        parent().store('pendingReset',True)
    return
'''


def build(target=None):
    """Run inside TD. Optional target is a parent COMP object or absolute path."""
    if target is None:
        target = me.parent()
    elif isinstance(target, str):
        target = op(target)
    if target is None:
        raise ValueError('Choose an existing parent COMP for the strand network')
    rootname = 'noodle_shape_fill'
    name, suffix = rootname, 2
    while target.op(name) is not None:
        name = rootname + '_' + str(suffix)
        suffix += 1
    c = target.create(baseCOMP, name)
    c.nodeX, c.nodeY = 0, 0
    c.color = (0.25,0.45,0.55)
    c.store('step',0)
    c.store('generation',1)
    c.store('pendingReset',True)

    def scalar(page, kind, name, label, val, lo=None, hi=None):
        p = getattr(page,'append'+kind)(name,label=label)[0]
        p.default = val
        p.val = val
        if lo is not None:
            p.min = p.normMin = lo
            p.clampMin = True
        if hi is not None:
            p.max = p.normMax = hi
            p.clampMax = True
        return p

    def menu(page,name,label,names,labels,index=0):
        p=page.appendMenu(name,label=label)[0]
        p.menuNames, p.menuLabels = names, labels
        p.default = index
        p.val = index
        return p

    sim=c.appendCustomPage('Simulation')
    scalar(sim,'Toggle','Run','Run',True)
    sim.appendPulse('Reset',label='Reset Simulation')
    scalar(sim,'Int','Width','Simulation Width',640,128,1920)
    scalar(sim,'Int','Height','Simulation Height',480,128,1080)
    scalar(sim,'Int','Pointcount','Strand Point Count',6144,64,30000)
    scalar(sim,'Float','Stepscale','Integration Scale',1.0,0.01,1.0)

    strand=c.appendCustomPage('Strand')
    scalar(strand,'Float','Restspacing','Rest Spacing (px)',1.0,0.1,4.0)
    scalar(strand,'Int','Neighbors','Neighbor Reach',20,1,40)
    scalar(strand,'Float','Spring','Spring Strength',50.0,0.0,100.0)
    scalar(strand,'Float','Repulsion','Density Repulsion',100.0,0.0,200.0)
    scalar(strand,'Float','Damping','Velocity Damping',0.03,0.0,0.3)
    scalar(strand,'Float','Maxforce','Force Limit',0.1,0.001,0.5)
    scalar(strand,'Float','Velocity','Velocity Scale',1.5,0.0,3.0)
    scalar(strand,'Float','Velsmooth','Velocity Smoothing',0.1,0.0,0.5)
    scalar(strand,'Float','Possmooth','Position Smoothing',0.01,0.0,0.1)
    scalar(strand,'Float','Blursigma','Density Blur Sigma (px)',10.0,0.5,20.0)
    scalar(strand,'Float','History','Density History',0.5,0.0,0.98)

    shape=c.appendCustomPage('Target')
    menu(shape,'Shape','Shape',['heart','circle','rectangle','external'],
         ['Heart','Circle','Rectangle','External TOP'])
    shape.appendTOP('Masktop',label='Mask TOP')
    scalar(shape,'Toggle','Maskalpha','External Mask Alpha',False)
    scalar(shape,'Float','Attraction','Shape Attraction',0.2,0.0,1.0)
    scalar(shape,'Float','Shapesize','Shape Scale',1.0,0.1,2.0)
    scalar(shape,'Float','Centerx','Shape Center X',0.5,0.0,1.0)
    scalar(shape,'Float','Centery','Shape Center Y',0.4,0.0,1.0)
    scalar(shape,'Float','Rotation','Shape Rotation',0.0,-180.0,180.0)
    scalar(shape,'Toggle','Invert','Invert Target',False)

    look=c.appendCustomPage('Look')
    scalar(look,'Float','Lineradius','Line Radius (px)',2.0,0.1,8.0)
    scalar(look,'Float','Feather','Line Feather (px)',1.0,0.01,4.0)
    for name,label,default in [('Ink','Strand Color',(1,1,1)),('Paper','Background',(0,0,0))]:
        pp=look.appendRGB(name,label=label)
        for p,val in zip(pp,default):
            p.default=val
            p.val=val
    scalar(look,'Toggle','Transparent','Transparent Background',False)
    menu(look,'View','Output View',['lines','mask','density','velocity'],
         ['Lines','Target Mask','Density Field','Velocity'])

    def setpar(node,name,value=None,expr=None):
        p=getattr(node.par,name,None)
        if p is None:
            raise RuntimeError('{} lacks parameter {}. TD build: {}'.format(node.path,name,app.build))
        if expr is not None: p.expr=expr
        else: p.val=value

    def image_format(node):
        setpar(node,'outputresolution','custom')
        setpar(node,'resolutionw',expr='int(parent().par.Width)')
        setpar(node,'resolutionh',expr='int(parent().par.Height)')
        setpar(node,'format','rgba32float')
        setpar(node,'resmult',False)

    blank=c.create(constantTOP,'zero_state')
    image_format(blank)
    for n in ('colorr','colorg','colorb','alpha'): setpar(blank,n,0)
    blank.nodeX,blank.nodeY=-600,200
    maskselect=c.create(selectTOP,'external_mask')
    setpar(maskselect,'top',expr="parent().par.Masktop.eval() or op('zero_state')")
    maskselect.nodeX,maskselect.nodeY=-600,-100

    uniforms=[
        ('uClock',["parent().fetch('step',0)",'parent().par.Run','parent().par.Stepscale',
                   "parent().fetch('generation',1)"]),
        ('uSim',['min(int(parent().par.Pointcount),int(parent().par.Width)*int(parent().par.Height)-1)',
                 'parent().par.Restspacing','parent().par.Neighbors','parent().par.Spring']),
        ('uMotion',['parent().par.Repulsion','parent().par.Damping','parent().par.Maxforce','parent().par.Velocity']),
        ('uSmooth',['parent().par.Velsmooth','parent().par.Possmooth','parent().par.Attraction','parent().par.Blursigma']),
        ('uLine',['parent().par.Lineradius','parent().par.Feather','parent().par.History',0]),
        ('uShape',['parent().par.Shape.menuIndex','parent().par.Shapesize',
                   'float(parent().par.Rotation)*0.017453292519943295','parent().par.Invert']),
        ('uCenter',['parent().par.Centerx','parent().par.Centery','parent().par.Maskalpha',0]),
        ('uInk',['parent().par.Inkr','parent().par.Inkg','parent().par.Inkb',1]),
        ('uPaper',['parent().par.Paperr','parent().par.Paperg','parent().par.Paperb',1]),
        ('uView',['parent().par.View.menuIndex','parent().par.Transparent',0,0]),
    ]

    def glsl(name,body,inputs,x,y):
        shader=c.create(textDAT,name+'_pixel')
        shader.text=COMMON+'\n'+body
        shader.nodeX,shader.nodeY=x,y-130
        node=c.create(glslmultiTOP,name)
        for inp in inputs: inp.outputConnectors[0].connect(node)
        if getattr(node.par,'compilebehavior',None) is not None:
            setpar(node,'compilebehavior','stalluntildone')
        setpar(node,'pixeldat',shader.name)
        # Clear generated vertex DAT: TD supplies the full-screen vertex shader.
        setpar(node,'vertexdat','')
        image_format(node)
        setpar(node,'inputfiltertype','nearest')
        setpar(node,'inputextenduv','hold')
        node.seq.vec.numBlocks=len(uniforms)
        for i,(uniform,values) in enumerate(uniforms):
            setpar(node,'vec{}name'.format(i),uniform)
            for axis,value in zip('xyzw',values):
                pname='vec{}value{}'.format(i,axis)
                if isinstance(value,str): setpar(node,pname,expr=value)
                else: setpar(node,pname,value)
        node.nodeX,node.nodeY=x,y
        info=c.create(infoDAT,name+'_info')
        setpar(info,'op',node.name)
        info.nodeX,info.nodeY=x,y-260
        return node

    feedback={}
    for i,key in enumerate(('a','b','d')):
        f=c.create(feedbackTOP,'feedback_'+key)
        f.inputConnectors[0].connect(blank)
        f.nodeX,f.nodeY=-400,300+i*150
        feedback[key]=f

    mask=glsl('target_mask',MASK,[maskselect],-350,-100)
    a=glsl('a_simulation',PASS_A,[feedback['a'],feedback['d']],-100,300)
    b=glsl('b_nearest',PASS_B,[a,feedback['b'],mask],150,300)
    cc=glsl('c_blur_x',PASS_C,[b],400,300)
    d=glsl('d_blur_y',PASS_D,[cc,feedback['d']],650,300)
    for key,node in [('a',a),('b',b),('d',d)]:
        setpar(feedback[key],'top',node.name)
    render=glsl('render',IMAGE,[b,d,mask,a],900,300)
    out=c.create(outTOP,'out1')
    out.inputConnectors[0].connect(render)
    out.nodeX,out.nodeY=1150,300
    out.display=True
    out.viewer=True

    readme=c.create(textDAT,'README')
    readme.text=README
    readme.nodeX,readme.nodeY=-600,800
    for i,(name,text) in enumerate(ORIGINAL_SOURCES.items()):
        dat=c.create(textDAT,'source_'+name)
        dat.text=text
        dat.nodeX,dat.nodeY=-600+180*i,1000

    clock=c.create(executeDAT,'clock')
    clock.par.active=False
    clock.text=CLOCK_CODE
    setpar(clock,'start',True)
    setpar(clock,'framestart',True)
    setpar(clock,'frameend',False)
    clock.nodeX,clock.nodeY=-350,800
    watch=c.create(parameterexecuteDAT,'controls')
    watch.par.active=False
    watch.text=PARAM_CODE
    setpar(watch,'op','..')
    setpar(watch,'pars','Reset Width Height Pointcount Restspacing Neighbors')
    setpar(watch,'onpulse',True)
    setpar(watch,'valuechange',True)
    watch.nodeX,watch.nodeY=-100,800
    watch.par.active=True
    clock.par.active=True
    c.par.Run=True
    print('Created {} — select it, press P, and use the custom pages.'.format(c.path))
    print('Keep timeline playing. Output: {}. Save your .toe / .tox.'.format(out.path))
    return c


def repair(c):
    """Repair a component created by revision 1; preserve its custom settings."""
    names={
        'target_mask':MASK,'a_simulation':PASS_A,'b_nearest':PASS_B,
        'c_blur_x':PASS_C,'d_blur_y':PASS_D,'render':IMAGE,
    }
    for name in list(names)+['clock','controls','feedback_a','feedback_b','feedback_d']:
        if c.op(name) is None:
            raise RuntimeError('Cannot repair {}: missing {}'.format(c.path,name))
    clock=c.op('clock')
    clock.par.active=False
    for name,body in names.items():
        node=c.op(name)
        if getattr(node.par,'compilebehavior',None) is not None:
            node.par.compilebehavior='stalluntildone'
        c.op(name+'_pixel').text=COMMON+'\n'+body
        node.par.format='rgba32float'
        # Existing revisions use uClock at vector block zero.
        node.par.vec0valuew.expr="parent().fetch('generation',1)"
        node.par.vec1valuex.expr=(
            'min(int(parent().par.Pointcount),int(parent().par.Width)*int(parent().par.Height)-1)')
    c.op('zero_state').par.format='rgba32float'
    for name in ('feedback_a','feedback_b','feedback_d'):
        feedback=c.op(name)
        feedback.par.reset=0
        feedback.par.format='rgba32float'
    c.op('controls').text=PARAM_CODE
    clock.text=CLOCK_CODE
    clock.par.framestart=True
    clock.par.frameend=False
    # Allocate a generation immediately, so initialization also works before
    # the next timeline callback. onFrameStart uses the same epoch afterward.
    c.store('generation',(int(c.fetch('generation',0))%1000000)+1)
    c.store('step',0)
    c.store('pendingReset',False)
    c.op('README').text=README
    clock.par.active=True
    print('Repaired {} — settings preserved. Press Reset to restart.'.format(c.path))
    return c


def install():
    target=me.parent()
    if target.op('a_simulation') is not None and target.op('feedback_a') is not None:
        return [repair(target)]
    candidates=[child for child in target.children
                if child.name.startswith('noodle_shape_fill')
                and child.isCOMP and child.op('a_simulation') is not None]
    if candidates:
        return [repair(child) for child in candidates]
    return [build(target)]


# Original uploaded sources are injected below, unchanged, for attribution / comparison.
ORIGINAL_SOURCES = {'buffera': '#define keyClick(a)   ( texelFetch(iChannel2,ivec2(a,0),0).x > 0.)\n\n#define  k ( .02 * R.x*R.y )\nMain \n    float i = _12(U);\n    Q = A(U);\n    \n    vec2 f = vec2(0);\n    \n    if ( i < k ) {\n    for (float j = -20.; j <= 20.; j++) \n        if (j!=0.) {//  && j+i>=0. && j+i<R.x*R.y) {\n        vec4 a = A(_21(mod(i+j,k)));\n        //if (j!=0. && j+i>=0. && j+i<R.x*R.y) {\n        //vec4 a = A(_21(i+j));\n        vec2 r = a.xy-Q.xy;\n        float l = length(r);\n        f += 50.*r/sqrt(l)*(l-abs(j))*(G1(j,10.)+2.*G1(j,5.));\n    }\n    for (float x = -2.; x <= 2.; x++)\n    for (float y = -2.; y <= 2.; y++) {\n        vec2 u = vec2(x,y);\n        vec4 d = D(Q.xy+u);\n        f -= 100.*d.w*u;\n    }\n    if (length(f)>.1) f = .1*normalize(f);\n    Q.zw += f-.03*Q.zw;\n    Q.xy += f+1.5*Q.zw*inversesqrt(1.+dot(Q.zw,Q.zw));\n    \n    vec4 m = .5*( A(_21(i-1.)) + A(_21(i+1.)) );\n    Q.zw = mix(Q.zw,m.zw,0.1);\n    Q.xy = mix(Q.xy,m.xy,0.01);\n    if (Q.x>R.x)Q.y=.5*R.y,Q.z=-10.;\n    if (Q.x<0.)Q.y=.5*R.y,Q.z=10.;\n    }\n     if (iFrame < 1 || keyClick(32)) {\n        if ( i > k ) \n          Q = vec4(R+i,0,0); \n        else\n          Q = vec4(.5*R + .25*R.y* cos( 6.28*i/k + vec2(0,1.57)), 0,0 );\n    //  Q = vec4(i-.5*R.x*R.y,.5*R.y,0,0);\n    }\n    \n\n}', 'bufferb': 'void XY (vec2 U, inout vec4 Q, vec4 q) {\n    if (length(U-A(_21(q.x)).xy)<length(U-A(_21(Q.x)).xy)) Q.x = q.x;\n}\nvoid ZW (vec2 U, inout vec4 Q, vec4 q) {\n    if (length(U-A(_21(q.y)).xy)<length(U-A(_21(Q.y)).xy)) Q.y = q.y;\n}\nMain\n    Q = B(U);\n    for (int x=-1;x<=1;x++)\n    for (int y=-1;y<=1;y++) {\n        XY(U,Q,B(U+vec2(x,y)));\n    }\n    XY(U,Q,vec4(Q.x-3.));\n    XY(U,Q,vec4(Q.x+3.));\n    XY(U,Q,vec4(Q.x-7.));\n    XY(U,Q,vec4(Q.x+7.));\n    if (I%12==0) \n        Q.y = _12(U);\n    else\n    {\n        float k = exp2(float(11-(I%12)));\n        ZW(U,Q,B(U+vec2(0,k)));\n        ZW(U,Q,B(U+vec2(k,0)));\n        ZW(U,Q,B(U-vec2(0,k)));\n        ZW(U,Q,B(U-vec2(k,0)));\n    }\n    XY(U,Q,Q.yxzw);\n    if (I<1) Q = vec4(_12(U));\n    \n    vec4 a1 = A(_21(Q.x));\n    vec4 a2 = A(_21(Q.x+1.));\n    vec4 a3 = A(_21(Q.x-1.));\n    float l1 = sg(U,a1.xy,a2.xy);\n    float l2 = sg(U,a1.xy,a3.xy);\n    float l = min(l1,l2);\n    Q.z = Q.w = smoothstep(2.,1.,l);\n    Q.w -= .2*heart(U);\n    \n}', 'bufferc': 'Main \n    Q = vec4(0);\n    for (float x = -30.; x <= 30.; x++)\n        Q += G1(x,10.)*B(U+vec2(x,0)).w;\n}', 'bufferd': 'Main \n    Q = vec4(0);\n    for (float y = -30.; y <= 30.; y++)\n        Q += G1(y,10.)*C(U+vec2(0,y)).w;\n        \n    Q = mix(Q,D(U),.5);\n}', 'common': '#define sqrt(a) clamp(sqrt(abs(a)),.1,1e3) // morimea stability fix\n\nvec2 R; int I;\n#define A(U) texture(iChannel0,(U)/R)\n#define B(U) texture(iChannel1,(U)/R)\n#define C(U) texture(iChannel2,(U)/R)\n#define D(U) texture(iChannel3,(U)/R)\n#define Main void mainImage(out vec4 Q, in vec2 U) { R = iResolution.xy; I = iFrame;\nfloat G2 (float w, float s) {\n    return 0.15915494309*exp(-.5*w*w/s/s)/(s*s);\n}\nfloat G1 (float w, float s) {\n    return 0.3989422804*exp(-.5*w*w/s/s)/(s);\n}\nfloat heart (vec2 u) {\n    u -= vec2(.5,.4)*R;\n    u.y -= 10.*sqrt(abs(u.x));\n    u.y *= 1.;\n    u.x *= .8;\n    if (length(u)<.35*R.y) return 1.;\n    else return 0.;\n}\n\nfloat _12(vec2 U) {\n\n    return clamp(floor(U.x)+floor(U.y)*R.x,0.,R.x*R.y);\n\n}\n\nvec2 _21(float i) {\n\n    return clamp(vec2(mod(i,R.x),floor(i/R.x))+.5,vec2(0),R);\n\n}\n\nfloat sg (vec2 p, vec2 a, vec2 b) {\n    float i = clamp(dot(p-a,b-a)/dot(b-a,b-a),0.,1.);\n\tfloat l = (length(p-a-(b-a)*i));\n    return l;\n}\n\nfloat hash (vec2 p)\n{\n\tvec3 p3  = fract(vec3(p.xyx) * .1031);\n    p3 += dot(p3, p3.yzx + 33.33);\n    return fract((p3.x + p3.y) * p3.z);\n}\nfloat noise(vec2 p)\n{\n    vec4 w = vec4(\n        floor(p),\n        ceil (p)  );\n    float \n        _00 = hash(w.xy),\n        _01 = hash(w.xw),\n        _10 = hash(w.zy),\n        _11 = hash(w.zw),\n    _0 = mix(_00,_01,fract(p.y)),\n    _1 = mix(_10,_11,fract(p.y));\n    return mix(_0,_1,fract(p.x));\n}\nfloat fbm (vec2 p) {\n    float o = 0.;\n    for (float i = 0.; i < 3.; i++) {\n        o += noise(.1*p)/3.;\n        o += .2*exp(-2.*abs(sin(.02*p.x+.01*p.y)))/3.;\n        p *= 2.;\n    }\n    return o;\n}\nvec2 grad (vec2 p) {\n    float \n    n = fbm(p+vec2(0,1)),\n    e = fbm(p+vec2(1,0)),\n    s = fbm(p-vec2(0,1)),\n    w = fbm(p-vec2(1,0));\n    return vec2(e-w,n-s);\n}\n', 'image': 'Main  Q = B( U ).zzzz; }\n'}

if __name__ == '__main__' or 'me' in globals():
    install()
