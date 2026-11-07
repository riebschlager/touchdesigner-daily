"""Validate already-loaded copies after at least one application frame has passed."""
def validate(demo,solver,directory):
    import json,numpy as np
    from pathlib import Path
    dest=Path(directory);dest.mkdir(parents=True,exist_ok=True)
    c=demo.op('fluid_solver_v3');r=c.op('runtime').module;sr=solver.op('runtime').module
    c.op('clock').par.active=False;solver.op('clock').par.active=False
    demo.par.Pause=True;solver.par.Pause=True
    checks={}
    def check(name,condition):
        checks[name]=bool(condition)
        if not condition:raise AssertionError(name)
    def img(node,name):
        o=node.op(name);o.cook(force=True);return o.numpyArray(delayed=False).copy()
    check('loaded demo source binding is relative',c.par.Mediatop.eval()==demo.op('CHARACTER'))
    check('loaded demo contains no external movie dependency',not demo.par.Moviefile.eval() and not demo.par.Externaltop.eval())
    check('loaded demo starts with empty fluid history',not img(c,'out2').any() and not img(c,'out7').any())
    check('loaded standalone starts empty',not img(solver,'out2').any() and not img(solver,'out9').any())
    check('loaded standalone has nine outputs',len(solver.outputConnectors)==9)
    for _ in range(12):r.tick(c)
    check('loaded demo source produces alpha',img(c,'out9')[:,:,3].max()>.9)
    check('loaded demo produces pigment and velocity',img(c,'out2')[:,:,3].max()>.1 and np.max(np.abs(img(c,'out3')[:,:,:2]))>.001)
    check('loaded demo retains high resolution display',img(c,'out1').shape==(640,960,4) and img(c,'out2').shape==(256,384,4))
    before=float(c.par.Simtime)
    demo.op('demo_controls').module.onPulse(demo.par.Step)
    check('loaded demo step callback works',float(c.par.Simtime)>before)
    demo.op('demo_controls').module.onPulse(demo.par.Reset)
    check('loaded demo reset callback works',float(c.par.Simtime)==0 and not img(c,'out2').any())
    solver.par.Mediatop=demo.op('CHARACTER')
    sr.tick(solver)
    check('loaded standalone accepts external RGBA',img(solver,'out9')[:,:,3].max()>.9 and img(solver,'out2')[:,:,3].max()>.01)
    check('both loaded components are error free',not demo.errors(recurse=True) and not solver.errors(recurse=True))
    result={'build':str(app.build),'checks':checks}
    (dest/'reload_validation.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
