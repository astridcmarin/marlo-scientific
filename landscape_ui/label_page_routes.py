"""Drug pages from the label release (docs/DRUG_PAGES_PLAN.md, step 5): an A to Z index, one page per active moiety or
fixed combination, each label's sections verbatim, and the labels that could not be placed.

The data are on the owner's MarloData drive; without it these pages say so (503) and show nothing else.
"""
from flask import Response, abort, render_template, request

from intelligence_store import label_pages_view as v

LETTERS = [chr(c) for c in range(ord('A'), ord('Z') + 1)] + ['#']


def register_label_pages(bp):
    def respond(template, status=200, **ctx):
        resp = Response(render_template(template, **ctx), status=status)
        resp.headers['Cache-Control'] = 'no-store'
        resp.headers['X-Content-Type-Options'] = 'nosniff'
        return resp

    def with_data(fn):
        try:
            pcon, lcon = v.connect()
        except v.LabelDataUnavailable as exc:
            return respond('landscape_message.html', 503,
                           message=f'The label data are not available here: {exc} The drug pages are built from the '
                                   'DailyMed release kept on the Marlo data drive.')
        try:
            return fn(pcon, lcon)
        finally:
            pcon.close()
            lcon.close()

    @bp.get('/labels/')
    def label_index():
        q = request.args.get('q', '').strip()
        letter = request.args.get('letter', '').strip().upper()
        if len(q) > 120 or (letter and letter not in LETTERS):
            abort(400)

        def page(pcon, lcon):
            rows = v.index(pcon, q=q, letter=letter if not q else '')
            return respond('landscape_labels_index.html', rows=rows, q=q, letter=letter, letters=LETTERS,
                           summary=None, build=v.build_summary(), checks=v.CHECKS)
        return with_data(page)

    @bp.get('/labels/unassigned')
    def label_unassigned():
        return with_data(lambda pcon, lcon: respond('landscape_labels_unassigned.html', rows=v.unassigned(pcon, lcon),
                                                    summary=None))

    @bp.get('/labels/label/<set_id>')
    def label_view(set_id):
        if len(set_id) > 64:
            abort(404)

        def page(pcon, lcon):
            lab = v.label_view(pcon, lcon, set_id.lower())
            if lab is None:
                abort(404)
            return respond('landscape_labels_label.html', lab=lab, summary=None)
        return with_data(page)

    @bp.get('/labels/<slug>')
    def label_drug_page(slug):
        number = request.args.get('page', 1, type=int)
        if len(slug) > 120:
            abort(404)

        def page(pcon, lcon):
            p = v.drug_page(pcon, lcon, slug, page=number or 0)
            if p is None:
                abort(404)
            return respond('landscape_labels_drug.html', p=p, summary=None)
        return with_data(page)
