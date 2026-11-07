"""Validate a disposable V3 movie demo with an optional local alpha movie fixture."""
def validate(demo,directory,movie_path=None):
    from pathlib import Path
    import json,numpy as np
    dest=Path(directory);dest.mkdir(parents=True,exist_ok=True)
    c=demo.op('fluid_solver_v3');r=c.op('runtime').module
    c.op('clock').par.active=False;c.op('controls').par.active=False;demo.op('demo_controls').par.active=False
    demo.par.Pause=True
    checks={}
    def check(name,condition):
        checks[name]=bool(condition)
        (dest/'demo_validation.json').write_text(json.dumps({'build':str(app.build),'checks':checks},indent=2))
        if not condition:raise AssertionError(name)
    def img(name):
        n=c.op(name);n.cook(force=True);return n.numpyArray(delayed=False).copy()
    for name,value in [('Width',192),('Height',128),('Displaywidth',480),('Displayheight',320),('Pressureiterations',30)]:getattr(c.par,name).val=value
    r.reset(c)
    for _ in range(5):r.tick(c)
    first=img('out9')
    for _ in range(25):r.tick(c)
    check('procedural figure changes pose',np.max(np.abs(img('out9')-first))>.1)
    check('procedural figure has clear background',img('out9')[0,0,3]==0 and img('out9')[:,:,3].max()>.99)
    check('animated figure releases pigment',img('out2')[:,:,3].max()>.1)
    check('animated figure drives velocity',np.max(np.abs(img('out3')[:,:,:2]))>.01)
    state=img('out2');source=img('out9');age=float(c.par.Simtime)
    r.advance(c,elapsed=1)
    check('demo pause holds source and fluid',np.array_equal(state,img('out2')) and np.array_equal(source,img('out9')))
    demo.op('demo_controls').module.onPulse(demo.par.Step)
    check('demo step advances playback',float(c.par.Simtime)>age and float(c.par.Mediatime)>age)
    demo.op('demo_controls').module.onPulse(demo.par.Reset)
    check('demo reset clears all fields',float(c.par.Simtime)==0 and not img('out2').any() and not img('out7').any() and not img('out9').any())
    if movie_path:
        demo.par.Moviefile=str(movie_path);r.reset(c)
        for _ in range(8):r.tick(c)
        before=img('out9')
        for _ in range(12):r.tick(c)
        check('movie source is selected',demo.op('choose_source').par.top.eval()==demo.op('movie_with_alpha'))
        check('movie decodes transparent alpha',img('out9')[0,0,3]==0 and img('out9')[:,:,3].max()>.9)
        check('movie frames change',np.max(np.abs(img('out9')-before))>.1)
        check('movie info supplies playback marker',c.par.Sourceposition.eval()>=0)
        saw_loop=False
        for _ in range(65):
            r.tick(c)
            if not c.fetch('Mediahistory'):saw_loop=True
        check('movie loop resets motion history',saw_loop)
        check('decoded movie drives dye and flow',img('out2')[:,:,3].max()>.1 and np.max(np.abs(img('out3')[:,:,:2]))>.001)
        demo.par.Externaltop=demo.op('animated_character');r.reset(c);r.tick(c)
        check('external TOP override takes precedence',demo.op('choose_source').par.top.eval()==demo.op('animated_character'))
        demo.par.Externaltop='';demo.par.Moviefile=''
    r.reset(c)
    for _ in range(70):r.tick(c)
    c.op('out1').save(str(dest/'preview.png'))
    c.op('out9').save(str(dest/'source.png'))
    check('demo operators have no errors',not demo.errors(recurse=True))
    result={'build':str(app.build),'component':demo.path,'checks':checks}
    (dest/'demo_validation.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
