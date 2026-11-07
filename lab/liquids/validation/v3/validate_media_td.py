"""GPU behavioral validation. In a Text DAT: module.validate(test_solver, directory).
Uses a disposable test copy; disables its clock/controls and leaves it paused.
"""
def validate(c,directory):
    import json,math,traceback
    import numpy as np
    from pathlib import Path
    dest=Path(directory);dest.mkdir(parents=True,exist_ok=True)
    r=c.op('runtime').module
    c.op('clock').par.active=False;c.op('controls').par.active=False
    checks={};metrics={}
    def check(name,condition):
        checks[name]=bool(condition)
        (dest/'media_validation.json').write_text(json.dumps({'build':str(app.build),'checks':checks,'metrics':metrics},indent=2))
        if not condition:raise AssertionError(name)
    def setp(name,val):
        p=getattr(c.par,name);p.mode=ParMode.CONSTANT;p.val=val
    def img(name):
        n=c.op(name);n.cook(force=True);return n.numpyArray(delayed=False).copy()
    def create(kind,name):
        api=getattr(op,'TDAPI',None)
        n=api.CreateOp(c.parent(),kind,name,x=-1600,y=-2000) if api else c.parent().create(kind,name)
        n.viewer=True;return n
    def reset():r.reset(c)
    fixture=create(glslTOP,'media_fixture')
    for name,val in [('mode','vertexpixel'),('glslversion','glsl460'),('format','rgba32float'),('outputresolution','custom'),('resolutionw',192),('resolutionh',128),('resmult',False)]:getattr(fixture.par,name).val=val
    fixture.par.pixeldat.eval().text='''layout(location=0) out vec4 fragColor;
    void main(){vec2 p=(vUV.st-.5)*vec2(1.5,1);float a=1.-smoothstep(.19,.205,length(p));
    vec3 color=vec3(.8,.2,.05)*(.7+.3*sin(vUV.s*170.)*sin(vUV.t*130.));
    fragColor=TDOutputSwizzle(vec4(color*a,a));}'''
    motion=create(constantTOP,'motion_fixture')
    protect=create(constantTOP,'protect_fixture')
    for node in (motion,protect):
        node.par.format='rgba32float';node.par.outputresolution='custom';node.par.resolutionw=96;node.par.resolutionh=64
    motion.par.colorr=.15;motion.par.colorg=-.08;motion.par.colorb=0;motion.par.alpha=1
    protect.par.colorr=1;protect.par.colorg=1;protect.par.colorb=1;protect.par.alpha=1
    for name,val in [('Pause',True),('Interiorrefresh',45),('Edgerefresh',8),('Appearancefade',4),('Interiorwarp',30),('Edgewarp',180),('Boundary','closed'),('Substeps',2),('Width',96),('Height',64),('Displaywidth',480),('Displayheight',320),
                     ('Emit',False),('Mediatop',fixture),('Protecttop',''),('Motiontop',''),('Sourceposition',-1),
                     ('Mediasync','simulation'),('Mediaenabled',True),('Inputalpha','premult'),('Mediax',0),('Mediay',0),
                     ('Mediascale',1),('Mediarotate',0),('Motionenabled',True),('Mediaemission',3),('Dyedecay',0),
                     ('Buoyancy',0),('Vorticity',0),('Velocitydecay',0),('Windx',0),('Windy',0),('Residue',False),
                     ('Pressureiterations',40),('Transparent',True),('Mediaemission',3),('Readability',.85)]:setp(name,val)
    reset();r.tick(c)
    check('nine public TOP outputs',len(c.outputConnectors)==9)
    check('display independent of fluid resolution',img('out1').shape==(320,480,4) and img('out2').shape==(64,96,4))
    check('prepared source has transparent background',img('out9')[:,:,3].max()>.99 and img('out9')[0,0,3]==0)
    check('first frame suppresses motion',not img('out8')[:,:,:3].any())
    check('texture emits colored dye',img('out2')[:,:,3].max()>.01 and img('out2')[:,:,0].max()>img('out2')[:,:,1].max())
    check('character refresh produces appearance',img('out7')[:,:,3].max()>.1)
    check('character contributes surface relief',img('out4')[:,:,0].max()>.001)
    check('surface normals normalized',np.allclose(np.linalg.norm(img('out5')[:,:,:3]*2-1,axis=2),1,atol=3e-6))
    for _ in range(3):r.tick(c)
    check('stationary image produces zero motion',np.max(np.abs(img('out8')[:,:,:2]))<1e-7)
    check('stationary image produces no fluid force',np.max(np.abs(img('out3')[:,:,:2]))<1e-7)
    setp('Mediax',1/96);r.tick(c)
    f=img('out8');a=img('source_current')[:,:,3]
    reliable=(f[:,:,2]>.5)&(a>.5)
    metrics['translation_confident_pixels']=int(reliable.sum())
    metrics['translation_median_uv_per_second']=float(np.median(f[:,:,0][reliable])) if reliable.any() else 0
    check('translation has confident local motion',reliable.sum()>20)
    check('translation direction and units',abs(metrics['translation_median_uv_per_second']-(1/96)/(1/60))<.08)
    check('movie motion stirs fluid',np.max(np.abs(img('out3')[:,:,:2]))>.001)
    r.reset_media(c);r.tick(c)
    check('reset motion suppresses impulse',not img('out8')[:,:,:3].any())
    setp('Motiontop',motion);reset();r.tick(c);r.tick(c)
    f=img('out8')
    check('external signed UV vectors preserve scale',np.allclose(f[:,:,:2],[.15,-.08],atol=1e-6))
    check('external confidence is accepted',np.allclose(f[:,:,2],1))
    motion.par.alpha=0;r.tick(c)
    check('external zero confidence rejects motion',not img('out8')[:,:,2].any())
    motion.par.alpha=1
    setp('Motionenabled',False);r.tick(c)
    check('motion disabled yields zero vectors',not img('out8')[:,:,:3].any())
    setp('Motionenabled',True);setp('Motiontop','')
    setp('Sourceposition',1.);reset();r.tick(c)
    setp('Mediax',2/96);setp('Sourceposition',.1);r.tick(c)
    check('loop or backward seek suppresses motion',not img('out8')[:,:,:3].any())
    setp('Sourceposition',-1)
    setp('Mediasync','external');setp('Sourceseconds',5);reset();r.prepare_media(c,1/60)
    # Separate source-update marker simulates another application frame without waiting for UI callbacks.
    r.state(c)['media_frame']=None;setp('Sourceseconds',6);r.prepare_media(c,1/60)
    check('large external time gap suppresses motion',not img('out8')[:,:,:3].any())
    r.state(c)['media_frame']=None;setp('Sourceseconds',4);r.prepare_media(c,1/60)
    check('external rewind suppresses motion',not img('out8')[:,:,:3].any())
    frame=img('out9');r.state(c)['media_frame']=absTime.frame;setp('Mediax',.3);r.prepare_media(c,1/60)
    check('external source captured once per application frame',np.array_equal(frame,img('out9')))
    setp('Mediasync','simulation');setp('Mediax',0)
    # Straight input must be multiplied once; transparent RGB must be discarded.
    straight=create(constantTOP,'straight_fixture')
    straight.par.format='rgba32float';straight.par.premultrgbbyalpha=False
    straight.par.colorr=.8;straight.par.colorg=.4;straight.par.colorb=.2;straight.par.alpha=.5
    setp('Mediatop',straight);setp('Inputalpha','straight');reset();r.tick(c)
    check('straight alpha is premultiplied once',np.allclose(img('out9')[160,240],[.4,.2,.1,.5],atol=1e-6))
    straight.par.alpha=0;r.tick(c)
    check('hidden RGB in transparent input is removed',not img('out9').any())
    check('transparent output has no hidden RGB',np.all(img('out1')[img('out1')[:,:,3]==0,:3]==0))
    # Rate integration with fixed source, no motion: changing substeps must not multiply pigment.
    setp('Mediatop',fixture);setp('Inputalpha','premult');setp('Motionenabled',False)
    setp('Substeps',1);reset()
    for _ in range(4):r.tick(c)
    one=img('out2')
    setp('Substeps',4);reset()
    for _ in range(4):r.tick(c)
    check('dye emission independent of substep count',np.allclose(img('out2'),one,atol=3e-6))
    setp('Substeps',2)
    state_before=[img(n) for n in ('out2','out3','out7','out9')];time_before=float(c.par.Simtime)
    r.advance(c,elapsed=10)
    check('pause freezes fluid appearance and source',all(np.array_equal(old,img(n)) for old,n in zip(state_before,('out2','out3','out7','out9'))))
    r.step(c)
    check('step advances fluid and media clock',float(c.par.Simtime)>time_before and abs(float(c.par.Mediatime)-float(c.par.Simtime))<1e-6)
    dye_before=img('out2');setp('Lightazimuth',-50);setp('Roughness',.6)
    check('material changes preserve fluid state',np.array_equal(dye_before,img('out2')))
    setp('Readability',0);setp('Interiorrefresh',0);setp('Edgerefresh',0);setp('Appearancefade',0)
    setp('Boundary','wrap');setp('Protecttop',protect);reset();r.prepare_media(c,1/60)
    r.capture(c,'a_a','media_frame');r.bind(c,'appearance_select','a_a');r.state(c)['a']=0
    original=img('out7')
    seed=create(scriptTOP,'velocity_seed');seed.par.format='rgba32float'
    seed.par.callbacks.eval().text="import numpy as np\ndef onCook(o):\n    a=np.zeros((64,96,4),np.float32);a[:,:,0]=.15;a[:,:,1]=-.08;o.copyNumpyArray(a)\n"
    local_seed=c.create(selectTOP,'velocity_fixture_select');local_seed.par.top=seed.path
    r.capture(c,'v_a',local_seed);r.bind(c,'velocity_read','v_a');r.state(c)['v']=0
    c.store('Dt',.05);r.update_appearance(c)
    check('protection mask prevents appearance advection',np.allclose(img('out7'),original,atol=1e-6))
    setp('Protecttop','');r.prepare_media(c,1/60);r.update_appearance(c)
    check('unprotected appearance follows fluid',np.max(np.abs(img('out7')-original))>.01)
    setp('Mediatop','');reset();r.tick(c)
    check('unbound source is clean transparent fallback',not img('out9').any() and not img('out2').any())
    setp('Mediatop',fixture);setp('Motionenabled',True);setp('Boundary','closed')
    for name,val in [('Readability',.85),('Interiorrefresh',45),('Edgerefresh',8),('Appearancefade',4),('Roughness',.28),('Lightazimuth',135)]:setp(name,val)
    reset();r.tick(c)
    for view in ('dye','height','normals','character','motion','source','divergence'):
        setp('View',view);check(view+' diagnostic is finite',np.isfinite(img('out1')).all())
    setp('View','dye');setp('Displaywidth',600);setp('Displayheight',400);reset();r.tick(c)
    check('display resize preserves separate grid',img('out1').shape==(400,600,4) and img('out2').shape==(64,96,4))
    setp('Mediatop',c.op('out1'))
    try:r.tick(c);rejected=False
    except ValueError:rejected=True
    check('self input is rejected before cooking',rejected)
    setp('Mediatop','not_an_existing_TOP')
    try:r.tick(c);rejected=False
    except ValueError:rejected=True
    check('invalid source path is reported',rejected)
    setp('Mediatop','');reset()
    for name in ('out1','out2','out3','out4','out5','out6','out7','out8','out9'):
        check(name+' finite after reset',np.isfinite(img(name)).all())
    check('all solver operators error free',not c.errors(recurse=True))
    result={'build':str(app.build),'checks':checks,'metrics':metrics,'component':c.path}
    (dest/'media_validation.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
