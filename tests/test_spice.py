"""Tests for the parts that break silently.

The bugs this app can actually afford are cosmetic. The ones it cannot are: a jar
missing from the layout (the visual points at an empty slot), a spice name the
validator cannot resolve (the visual points at nothing), and a salt conversion
that is off by a brand (the food is inedible). Those get pinned here.
"""

from __future__ import annotations

import io
import os
import re
from pathlib import Path

import pytest

from spice import config, db, photos, prompt, rack, schema


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """A fresh database per test, so ordering never matters."""
    monkeypatch.setattr(db.config, 'DB_PATH', tmp_path / 'test.db')
    monkeypatch.setattr(db.config, 'DATA_DIR', tmp_path)
    # Third guard on the vault. vault._enabled() already refuses to run under
    # pytest, but the suite drives generation to a 200 at eleven call sites
    # against fresh databases where ids restart at 1 -- so if that guard is ever
    # weakened, this keeps a dozen fake dinners out of the real Obsidian vault.
    monkeypatch.setattr(db.config, 'TODO_FILE', tmp_path / 'Recipes.md')
    if hasattr(db._local, 'conn'):
        del db._local.conn
    db.ensure_schema()
    yield
    if hasattr(db._local, 'conn'):
        db._local.conn.close()
        del db._local.conn


# ── the rack ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize('written', ['red pepper powder', 'red chili powder',
                                     'ground red pepper', 'chili', 'chilli'])
def test_genuinely_ambiguous_chile_names_never_auto_resolve(written):
    # These name different chiles to different cooks. 'red chili powder' is
    # Cayenne (heat 8) in one kitchen and Kashmiri (heat 2) in another -- a
    # four-fold error -- and plain containment would hand it to the American
    # "Chili Powder" BLEND, quietly adding cumin and oregano to an Indian dish.
    # They must surface as unresolved so the recipe names a chile.
    assert rack.resolve(written) is None


def test_every_jar_we_own_is_placed_exactly_once():
    placed = [k for shelf in rack.RACKS
              for row in rack.DEFAULT_LAYOUT[shelf] for k in row]
    assert len(placed) == len(set(placed))
    assert set(placed) == set(rack.ALL_BY_KEY)


# ── name resolution ──────────────────────────────────────────────────────────

@pytest.mark.parametrize('written, expected', [
    ('Cumin', 'cumin'),
    ('ground cumin', 'cumin'),
    ('JEERA', 'cumin'),
    ('Kashmiri chilli', 'kashmiri_chili'),
    ('kashmiri mirch', 'kashmiri_chili'),
    ('red pepper flakes', 'crushed_chili'),
    ('Korean chili flakes', 'gochugaru'),
    ('Silk Chili (Aleppo)', 'silk_chili'),
    ('aleppo pepper', 'silk_chili'),
    ('urfa biber', 'black_urfa_chili'),
    ('asafoetida', 'wild_hing'),
    ('dried fenugreek leaves', 'kasuri_methi'),
    ('wood ear mushroom', 'black_fungus'),
    ('five spice', 'five_spice'),
    ("za'atar", 'zaatar'),
    ('zaatar', 'zaatar'),
    ('monosodium glutamate', 'msg'),
])
def test_resolve_aliases(written, expected):
    spice = rack.resolve(written)
    assert spice is not None, f'{written!r} did not resolve'
    assert spice.key == expected


def test_a_misspelt_field_in_the_rack_file_stops_the_app():
    """Rule: a jar's salt is subtracted from the dish. A typo in `salt_per_tbsp` that was quietly
    ignored would count as no salt, and every dish using the jar would be over-salted."""
    jar = {'key': 'soy', 'name': 'Soy', 'form': 'sauce', 'stage': 'mid', 'color': '#000',
           'note': 'Salty.'}
    assert rack._jar({**jar, 'salt_per_tbsp': 2.4}, set()).salt_per_tbsp == 2.4
    with pytest.raises(ValueError, match='soy.*salt_per_tablespoon'):
        rack._jar({**jar, 'salt_per_tablespoon': 2.4}, set())


@pytest.mark.parametrize('written', [
    # 'onion salt' used to belong here. We own it now, so it resolves -- which is
    # exactly the point of the list: it names things NOT in the kitchen.
    'truffle salt', 'garlic salt', 'celery salt', 'chili oil',
    'jerk chicken', 'fresh ginger root', 'lemon zest',
])
def test_a_longer_phrase_never_collapses_onto_a_shorter_jar(written):
    # The containment fallback used to resolve anything ending in "salt" to the
    # kosher salt on the stove shelf — which both lit the wrong jar and silently
    # dropped a real shopping-list item. These must stay unresolved so they land
    # in `from_kitchen` with a warning.
    assert rack.resolve(written) is None


# ── measurements ─────────────────────────────────────────────────────────────


_FRACTION_VALUES = {'1/8': 0.125, '1/4': 0.25, '1/3': 1 / 3, '1/2': 0.5,
                    '2/3': 2 / 3, '3/4': 0.75}


def _read_back(text: str) -> float:
    """Read a rendered amount the way the cook does, and total it in teaspoons."""
    total = 0.0
    for part in text.split('+'):
        part = part.strip()
        multiplier = 3 if schema.TBSP in part else 1
        value = 0.0
        for token in part.replace(schema.TBSP, '').replace(schema.TSP, '').split():
            value += _FRACTION_VALUES.get(token, 0) or float(token)
        total += value * multiplier
    return total


@pytest.mark.parametrize('tsp', [x / 8 for x in range(1, 97)])
def test_every_printed_amount_is_measurable_and_means_what_it_says(tsp):
    """Two things at once, because the first test of this only checked one.

    The original swept the range collecting fraction TOKENS and compared them to
    an allowed set. `1/8` is in that set, so `format_tsp(3.5)` returning
    "1 1/8 TBsp" sailed through -- and an eighth of a TABLESPOON is 0.375 tsp,
    the exact unmeasurable amount that deleting 3/8 was supposed to abolish. A
    token is only measurable with respect to its unit.

    So this also reads the rendered string back and checks it still means the
    number that went in. A label nobody can measure and a label that lies are the
    same failure from the cook's side of the counter.
    """
    text = schema.format_tsp(tsp)
    for token in text.split():
        if '/' in token:
            assert token in _FRACTION_VALUES, f'{text!r}: no spoon measures {token}'
    assert abs(_read_back(text) - tsp) <= 0.13, f'{text!r} does not read back as {tsp}'


def test_zero_grams_of_salt_is_a_failed_recipe_not_a_valid_one():
    # It rendered as an empty string into the largest element on the card. The
    # old guard tested `in (None, '')`, which zero walks straight past.
    errors = schema.shape_errors({
        'dish': 'D', 'cuisine': 'C', 'why': 'w', 'confidence': 'proven',
        'portion_lb': 1, 'salt': {'grams': 0, 'msg_grams': 0, 'rationale': 'r'},
        'blend': [{'spice': 'Cumin', 'amount': '1 TEAsp', 'tsp': 1,
                   'stage': 'bloom', 'why': 'w'}],
        'from_kitchen': [], 'steps': [{'title': 't', 'body': 'b', 'heat': 'none'}],
    })
    assert any('salt.grams' in e for e in errors)


def test_spoonify_converts_the_grams_the_model_repeats_in_prose():
    # The model is told to answer in grams and then talk in spoons. It does the
    # first reliably and the second only mostly, and a step body that says
    # "sprinkle 7.5g" beside a panel that says "1 1/4 TEAsp" is the two-unit
    # confusion arriving through the back door.
    assert schema.spoonify('Sprinkle 7.5g of salt over the beef.', 6.0) == \
        'Sprinkle 1 1/4 TEAsp of salt over the beef.'
    # The setup sentence carries the subject into the next one.
    assert 'g ' not in schema.spoonify(
        'Measure out the salt. Sprinkle 7.5g evenly over the beef.', 6.0)
    # MSG is a different density, and is converted as itself.
    assert schema.spoonify('MSG is 1.5g.', 6.0) == 'MSG is 1/4 TEAsp.'
    # The smallest spoon is a phrase, not a number, and needs the preposition.
    assert schema.spoonify('Add 0.5g salt at a time.', 6.0) == \
        'Add a pinch of salt at a time.'


def test_spoonify_leaves_alone_the_grams_that_are_not_salt():
    # A weight of meat is not a quantity of seasoning, and converting it would
    # print a recipe calling for three cups of salt. Two guards: the sentence has
    # to be about salt, and the figure has to be seasoning-sized.
    assert schema.spoonify('Add 250g of tomatoes and season.', 6.0) == \
        'Add 250g of tomatoes and season.'
    assert schema.spoonify('Sear the beef for 6 minutes. Add 15g butter.', 6.0) == \
        'Sear the beef for 6 minutes. Add 15g butter.'
    assert '454g' in schema.spoonify('Beef: 454g at 1.65% needs 7.5g salt.', 6.0)


def _dialled(**overrides):
    blend = [{'spice': 'cumin', 'tsp': 1, 'amount': '1 tsp', 'stage': 'bloom', 'step': 1},
             {'spice': 'cayenne', 'tsp': 0.5, 'amount': '1/2 tsp', 'stage': 'bloom', 'step': 1},
             {'spice': 'cajun', 'tsp': 2, 'amount': '2 tsp', 'stage': 'mid', 'step': 2}]
    base = _payload(blend=blend, heat_level=4, servings=2,
                    from_kitchen=[{'item': 'serrano', 'amount': '2, sliced'},
                                  {'item': 'yellow onion', 'amount': '1 1/2 TBsp, grated'}],
                    steps=[{'n': 1, 'title': 'Bloom', 'heat': 'medium', 'minutes': 6,
                            'body': 'Add 1 tbsp oil and 1/2 tsp cayenne; cook 6 minutes at 350F.',
                            'watch_for': ''}])
    base.update(overrides)
    return schema.normalise(base)


def test_people_dial_scales_bowls_steps_and_shopping_list_together():
    payload = schema.adjust(_dialled(), serves=4)
    bowl = {i['name']: i['amount'] for g in payload['blend_groups'] for i in g['items']}
    assert bowl['Cumin'] == '2 TEAsp'           # the bowls are what the card shows
    assert payload['steps'][0]['spices'][0]['amount'] == '2 TEAsp'
    kitchen = {k['item']: k['amount'] for k in payload['from_kitchen']}
    assert kitchen['serrano'] == '4, sliced'
    assert kitchen['yellow onion'] == '3 TBsp, grated'     # not "2 1 TBsp"
    assert payload['salt']['grams'] == 12
    body = payload['steps'][0]['body']
    assert '2 TBsp oil' in body and '6 minutes' in body and '350F' in body
    assert payload['scaling'] == {'serves': 4, 'base_serves': 2, 'heat': 'hot',
                                  'base_heat': 'hot', 'heat_dial': True, 'changed': True}


# ── validating what the model returns ────────────────────────────────────────

def _payload(**overrides):
    base = {
        'title': 'Test dish', 'cuisine': 'Korean', 'protein': 'chicken thighs',
        'portion_lb': 1, 'confidence': 'well_trodden', 'why_this': 'because',
        'heat_level': 4, 'pan': 'cast iron',
        'times': {'prep_min': 10, 'marinate_min': 0, 'cook_min': 15, 'total_min': 25},
        'blend': [], 'salt': {'grams': 6, 'msg_grams': 0, 'when': 'ahead',
                              'rationale': '1 lb x 5.6g'},
        'from_kitchen': [], 'steps': [], 'salt_check': 'taste it',
        'serve_with': 'rice', 'leftovers': 'fridge',
    }
    base.update(overrides)
    return base


def test_unknown_spice_moves_to_the_shopping_list():
    payload = _payload(blend=[
        {'spice': 'Cumin', 'amount': '1 tsp', 'tsp': 1, 'stage': 'bloom',
         'step': 1, 'why': 'base'},
        {'spice': 'Truffle Salt', 'amount': '1 tsp', 'tsp': 1, 'stage': 'mid',
         'step': 1, 'why': 'nope'},
    ])
    out = schema.normalise(payload)
    assert [i['spice_key'] for i in out['blend']] == ['cumin']
    assert any('Truffle Salt' in w for w in out['warnings'])
    assert out['from_kitchen'][0]['item'] == 'Truffle Salt'


# ── the feedback loop ────────────────────────────────────────────────────────


# ── re-shelving ──────────────────────────────────────────────────────────────


# ── prompt assembly ──────────────────────────────────────────────────────────


# ── the whole path, through HTTP, with the model stubbed ─────────────────────

MODEL_REPLY = {
    'title': 'Gochujang Thighs', 'cuisine': 'Korean', 'protein': 'chicken thighs',
    'portion_lb': 1.5, 'confidence': 'well_trodden',
    'why_this': 'Korean has not come up yet.', 'heat_level': 4,
    'pan': 'cast iron, holds heat through three batches',
    'times': {'prep_min': 15, 'marinate_min': 60, 'cook_min': 20, 'total_min': 95},
    'blend': [
        {'spice': 'Gochugaru', 'amount': '1 tbsp', 'tsp': 3, 'stage': 'mid',
         'step': 3, 'why': 'fruity heat'},
        {'spice': 'garlic powder', 'amount': '2 tsp', 'tsp': 2, 'stage': 'mid',
         'step': 3, 'why': 'the whole point'},
        {'spice': 'toasted sesame', 'amount': '1 tsp', 'tsp': 1, 'stage': 'garnish',
         'step': 4, 'why': 'texture'},
        # Not a jar -- must land in from_kitchen rather than on the rack.
        {'spice': 'fresh ginger', 'amount': '1 thumb', 'tsp': 0, 'stage': 'early',
         'step': 2, 'why': 'brightness'},
    ],
    'salt': {'grams': 8.4, 'msg_grams': 1.5, 'when': '45 min ahead, dry',
             'rationale': '1.5 lb x 5.6 g/lb, minus 20% for the MSG'},
    'from_kitchen': [{'item': 'gochujang', 'amount': '2 tbsp'}],
    'steps': [
        {'n': 1, 'title': 'Salt', 'body': 'Salt the bare thighs.', 'minutes': 45,
         'heat': 'none', 'watch_for': 'Surface should look dry and tacky.'},
        {'n': 2, 'title': 'Marinate', 'body': 'Gochujang and ginger.', 'minutes': 60,
         'heat': 'none', 'watch_for': ''},
        {'n': 3, 'title': 'Sear', 'body': 'Batches. Spices after the sear.',
         'minutes': 12, 'heat': 'medium_low', 'watch_for': 'Steady sizzle, no smoke.'},
        {'n': 4, 'title': 'Finish', 'body': 'Sesame on the plate.', 'minutes': 1,
         'heat': 'none', 'watch_for': ''},
    ],
    'salt_check': 'Taste one piece before the last batch.',
    'serve_with': 'Short-grain rice.', 'leftovers': 'Three days, fridge.',
}


# A tailnet address, and the only credential the app has (see spice/auth.py).
# Anything driving the owner's own screens must arrive from one -- there is no
# header, code or cookie that can stand in for it.
PEER_ADDR = '100.101.102.103'
PEER = {'REMOTE_ADDR': PEER_ADDR}


@pytest.fixture
def client(monkeypatch):
    """The owner, on his own network. Every request carries a peer address."""
    from spice import api as api_module, openrouter
    monkeypatch.setattr(openrouter, 'generate',
                        lambda *a, **k: (dict(MODEL_REPLY), {'model': 'stub'}))
    app = api_module.create_app()
    app.config['TESTING'] = True
    test_client = app.test_client()
    test_client.environ_base['REMOTE_ADDR'] = PEER_ADDR
    return test_client


def test_layout_endpoint_refuses_a_broken_arrangement(client):
    good = [{'spice_key': k, **v} for k, v in db.layout().items()]
    assert client.post('/api/rack/layout', json={'placements': good}).status_code == 200

    dropped = good[:-1]
    assert client.post('/api/rack/layout', json={'placements': dropped}).status_code == 400

    collided = [dict(p) for p in good]
    collided[1].update(rack=collided[0]['rack'], row=collided[0]['row'],
                       col=collided[0]['col'])
    assert client.post('/api/rack/layout', json={'placements': collided}).status_code == 400


def test_the_default_salt_is_the_one_actually_in_the_kitchen():
    # Not a cosmetic default. This kitchen uses fine iodized table salt, while
    # the instructions this app replaced were written for Diamond Crystal -- so
    # the stated target (1 tsp/lb = 0.62% of weight) and the actual practice
    # (1 tsp/lb of table salt = 1.32%) were never the same number. Flipping this
    # back to Diamond Crystal would halve every recipe's salt.
    label, grams_per_tsp = db.salt_brand()
    assert label == 'fine table salt'
    assert grams_per_tsp == 6.0


def test_a_bad_rating_cannot_drag_salt_below_the_proven_rate():
    # The floor used to be the literal words "about 1% of the dish weight",
    # written when the baseline was 1.23%. Against 1.65% that let a single
    # salt_delta=+2 rating cut 30% -- landing at 1.16%, BELOW the retired 5.6
    # value that prompt.md spends five paragraphs repudiating, and inside the
    # conventional band the same prompt forbids sixteen lines later. One
    # disappointing dinner should not overturn four good ones.
    rate = float(db.setting('salt_grams_per_lb'))
    block = prompt.calibration_block(2.0, 0.0, rated=6, salt_rate=rate)
    floor = float(re.search(r'never below ([\d.]+)g', block).group(1))
    assert floor >= 5.6, f'floor {floor}g is under the retired baseline'
    assert floor / 453.6 * 100 > 1.2


def test_the_salt_baseline_matches_what_the_good_dishes_actually_used():
    # 1 1/4 tsp of THIS kitchen's salt per pound -- 7.5g, 1.65% of the meat's
    # weight, measured out. That is what the 9.5, the two 9s and the 8.5 were
    # all seasoned at.
    #
    # The old baseline was 5.6g, reverse-engineered from the 7/10 Tex Mex, and
    # was wrong twice over: it calibrated to a dish that was rated UNDER-salted,
    # and it ignored that the same dish was a rice bowl, so the shortfall was
    # dilution rather than rate. Worse, 5.6g measured lands at about 0.99% once
    # the usual fifth is left on hands and bowls -- which is precisely the
    # number that had been judged slightly under in the first place.
    grams_per_lb = float(db.setting('salt_grams_per_lb'))
    percent = grams_per_lb / 453.6 * 100
    assert 1.5 < percent < 1.8, f'{percent:.2f}% is outside the calibrated band'


# ── the rating reminder in the vault ─────────────────────────────────────────

@pytest.fixture
def live_vault(tmp_path, monkeypatch):
    """Let vault.py actually run, pointed somewhere harmless.

    It refuses to do anything while PYTEST_CURRENT_TEST is set, which is the
    guard that keeps the suite out of the real Obsidian vault -- so testing it
    at all means lifting that guard and replacing it with a temp path.

    The guard is overridden by replacing `_enabled` rather than by deleting the
    environment variable: pytest re-sets PYTEST_CURRENT_TEST at the start of
    every phase, so a delenv in a fixture is gone again by the time the test
    body runs. That the guard itself works is proved separately, below.
    """
    from spice import vault
    monkeypatch.setattr(vault, '_enabled', lambda: True)
    monkeypatch.setattr(db.config, 'TODO_FILE', tmp_path / 'Recipes.md')
    monkeypatch.setattr(db.config, 'DATA_DIR', tmp_path)
    monkeypatch.setattr(db.config, 'tailnet_url', lambda: 'http://box.ts.net:5003')
    return vault


def test_a_deleted_line_stays_deleted(live_vault):
    # Removing a line in Obsidian is a durable "stop asking me". Rating the
    # recipe afterwards must not resurrect it.
    live_vault.add_recipe(8, 'Gochujang Beef Bowl')
    db.config.TODO_FILE.write_text(live_vault._FRONTMATTER, encoding='utf-8')
    live_vault.mark_rated(8)
    assert '#8' not in db.config.TODO_FILE.read_text(encoding='utf-8')


def test_the_vault_is_untouched_while_running_under_pytest(tmp_path, monkeypatch):
    # The guard every other test in this file relies on. tmp_path EXISTS, so the
    # only thing standing between this suite and the owner's real Obsidian vault
    # is the pytest check inside _enabled() -- which is what this pins. Note the
    # other vault tests override _enabled rather than clearing the environment
    # variable, because pytest re-sets it at the start of every phase.
    monkeypatch.setattr(db.config, 'TODO_FILE', tmp_path / 'Recipes.md')
    from spice import vault
    assert vault._enabled() is False
    vault.add_recipe(1, 'Anything')
    assert not (tmp_path / 'Recipes.md').exists()


# ── the pantry decisions ─────────────────────────────────────────────────────


# ── the public boundary ──────────────────────────────────────────────────────
# The app is deliberately on the open internet, with a metered API key behind it.
# These are the tests that say what a stranger may and may not reach.

from spice import auth  # noqa: E402


@pytest.fixture
def public(monkeypatch):
    """An app reached the way a stranger reaches it: not from the tailnet.

    Flask's test client presents no REMOTE_ADDR unless one is given, which is
    exactly the stranger case. Pass `environ_base=PEER` to make a request AS the
    owner -- there is no header, token or code that can do it, which is the whole
    point of the design under test.
    """
    from spice import api as api_module, openrouter
    monkeypatch.setattr(openrouter, 'generate',
                        lambda *a, **k: (dict(MODEL_REPLY), {'model': 'stub'}))
    # The development override would make every assertion below vacuously pass,
    # so it is forced off rather than assumed off.
    monkeypatch.setattr(auth.config, 'OPEN_ACCESS', False)
    app = api_module.create_app()
    app.config['TESTING'] = True
    return app.test_client()


def test_a_write_from_another_website_is_refused(public, monkeypatch):
    """Security, 2026-12-27: any page open on a tailnet device could archive recipes, and one
    that pointed its own name at this machine could do anything, asking included."""
    monkeypatch.setattr(auth.config, 'tailnet_name', lambda: 'box.tail0.ts.net')

    def post(origin, **headers):
        return public.post('/api/settings', json={}, base_url='http://100.80.0.1:5003',
                           environ_base=PEER,
                           headers={**({'Origin': origin} if origin else {}), **headers})

    for origin in ('https://evil.example', 'null', 'http://100.80.0.1:9999',
                   'http://box.evil.example:5003', 'http://localhost:5181'):
        response = post(origin)
        assert response.status_code == 403, origin
        assert 'Access-Control-Allow-Origin' not in response.headers
    for origin in (None, 'http://100.80.0.1:5003', 'http://127.0.0.1:5003', 'http://box:5003',
                   'http://box.tail0.ts.net:5003'):
        assert post(origin).status_code == 200, origin
    # The dev server only counts while SPICE_OPEN is on.
    monkeypatch.setattr(auth.config, 'OPEN_ACCESS', True)
    assert post('http://localhost:5181').status_code == 200


def test_a_foreign_name_pointed_at_this_machine_gets_the_visitor_view(public, monkeypatch):
    """Security, 2026-12-31: a hostile site can point its own name at the tailnet address, and a
    browser on the tailnet then lets its page read the settings and the rating notes."""
    monkeypatch.setattr(auth.config, 'tailnet_name', lambda: 'box.tail0.ts.net')
    recipe_id = db.save_recipe(schema.normalise(_payload()), {'query': 'x', 'model': 'test'})
    db.rate(recipe_id, 9, notes='too private to print')

    def call(host, path, method='get', **kwargs):
        return getattr(public, method)(path, base_url='http://100.80.0.1:5003',
                                       environ_base=PEER, headers={'Host': host}, **kwargs)

    for host in ('evil.example:5003', 'evil.example', 'box.evil.example:5003', '100.80.0.2:5003'):
        assert call(host, '/api/settings').status_code == 401, host
        assert call(host, '/api/settings', 'post', json={}).status_code == 401, host
        assert call(host, '/api/health').get_json()['authed'] is False, host
        assert call(host, '/api/recipes').get_json()['recipes'][0]['notes'] is None, host
        assert call(host, f'/api/recipes/{recipe_id}').get_json()['rating']['notes'] == '', host
    for host in ('100.80.0.1:5003', 'box:5003', 'BOX.tail0.ts.net:5003', 'box.tail0.ts.net.:5003'):
        assert call(host, '/api/settings').status_code == 200, host


def test_rating_notes_stay_private(public):
    recipe_id = db.save_recipe(schema.normalise(_payload()),
                               {'query': 'x', 'model': 'test'})
    db.rate(recipe_id, 9, notes='too private to print')
    for caller in ({}, {'environ_base': PEER}):
        listed = public.get('/api/recipes', **caller).get_json()['recipes'][0]
        entry = public.get(f'/api/recipes/{recipe_id}', **caller).get_json()
        shown = caller != {}
        assert (listed['notes'] == 'too private to print') is shown
        assert (entry['rating']['notes'] == 'too private to print') is shown
        assert entry['rating']['overall'] == 9          # the score itself is public


@pytest.mark.parametrize('method, path', [
    ('post', '/api/ask'),                 # the one that spends money
    ('get', '/api/settings'),
    ('post', '/api/settings'),
    ('get', '/api/models'),
    ('get', '/api/rack/proposal'),
    ('post', '/api/rack/state'),
    ('post', '/api/rack/layout'),
])
def test_everything_else_is_shut(public, method, path):
    assert getattr(public, method)(path, json={}).status_code == 401


def test_a_failing_ask_still_counts_against_the_cap(public, monkeypatch):
    """The critical one: failures used to be free and therefore unlimited.

    A recipe row is only written when the whole pipeline succeeds, so counting
    recipes made every failed ask invisible — while a single failure still fires
    up to three billed completions through the schema fallback chain. A client
    stuck in a retry loop could spend without bound while the cap read zero.
    """
    from spice import openrouter
    billed = []

    def always_fails(system, user, model, on_attempt=None):
        for _ in range(3):                       # the fallback chain, all billed
            if on_attempt:
                on_attempt(model)
            billed.append(model)
        raise openrouter.OpenRouterError('model returned prose')

    monkeypatch.setattr(openrouter, 'generate', always_fails)
    db.set_setting('daily_ask_limit', '6')

    for _ in range(2):
        assert public.post('/api/ask', json={'query': 'x'},
                           environ_base=PEER).status_code == 502
    assert len(billed) == 6
    assert db.one('SELECT COUNT(*) c FROM recipes')['c'] == 0, 'no recipe was saved'
    assert auth.asks_today() == 6, 'billed calls were not counted'

    stopped = public.post('/api/ask', json={'query': 'x'}, environ_base=PEER)
    assert stopped.status_code == 429
    assert len(billed) == 6, 'the cap did not stop the third attempt'


def test_the_dev_override_opens_everything_and_is_off_by_default(public, monkeypatch):
    """SPICE_OPEN exists so the Vite dev server can reach the owner's screens.

    It is the only thing besides a peer address that opens the app, and loopback
    is also where the public tunnel lands -- so left on in production it hands
    the internet the spend. Hence: environment variable, default off, and the
    settings screen shows it in red.
    """
    assert public.get('/api/settings').status_code == 401       # default

    monkeypatch.setattr(auth.config, 'OPEN_ACCESS', True)
    assert public.get('/api/settings').status_code == 200
    body = public.get('/api/health').get_json()
    assert body['authed'] is True
    # Distinguishable from a real peer, which is what the warning hangs off.
    assert body['via_tailnet'] is False


# ── the frozen demo ──────────────────────────────────────────────────────────


def test_the_demo_only_uses_spoons_that_exist():
    """Owner, 2026-08-23: never 3/8, no spoon measures it. The demo is a saved file, so the
    prompt's rule doesn't reach it: it showed 3/8 until 2027-01-01."""
    from spice import recipes
    demo = recipes.demo_recipe()
    amounts = [row['amount'] for row in demo['blend'] + demo['from_kitchen']]
    words = ' '.join(amounts + [step['body'] for step in demo['steps']])
    assert set(re.findall(r'\d+/\d+', words)) <= {'1/8', '1/4', '1/3', '1/2', '2/3', '3/4'}


def test_salt_stays_in_spoons_for_a_crowd():
    """AGENTS.md: the screen shows only spoons. At 9 people the demo said "35 g salt" (2027-01-01)."""
    from spice import recipes
    for serves in (9, 24):
        demo = recipes.demo_recipe(serves)
        prose = [demo['salt']['when'], demo['salt']['rationale']] + [s['body'] for s in demo['steps']]
        assert not re.search(r'\d\s*g\b', ' '.join(prose)), serves
    # Meat and packs stay weights, however many they feed.
    for kept in ('Salt the 2043 g of pork.', 'Season, then add the 200 g pack of tofu.'):
        assert schema.spoonify(kept, 6.0, 7.0) == kept
    for grams in (32, 50):
        halved = schema.scale_text(f'Season the {grams} g of bacon.', 0.5)
        assert schema.spoonify(halved, 6.0, 0.5) == f'Season the {grams // 2} g of bacon.'


def test_the_salt_panel_never_shows_grams():
    """AGENTS.md: the screen shows only spoons. Recipe 6 said "put 8.4g on the bare chicken",
    which never says salt, until 2027-01-01."""
    from spice import recipes
    line = 'Put 8.4g on the bare chicken.'
    card = recipes.decorate({'salt': {'grams': 8.4, 'when': line, 'rationale': line},
                             'salt_check': line})
    for text in (card['salt']['when'], card['salt']['rationale'], card['salt_check']):
        assert text == 'Put 1 1/2 TEAsp on the bare chicken.'
    for kept in ('The 25 g packet has its own.', 'It has 320 mg sodium per 28 g.'):
        assert schema.spoonify(kept, 6.0, about_salt=True) == kept


# ── settings ─────────────────────────────────────────────────────────────────


@pytest.mark.parametrize('key, bad', [
    ('salt_grams_per_lb', ''), ('salt_grams_per_lb', '0'), ('salt_grams_per_lb', '-7.5'),
    ('salt_grams_per_lb', 'nan'), ('salt_grams_per_lb', 'inf'), ('salt_grams_per_lb', '7.5g'),
    ('model', ''), ('model', '   '), ('model', None),
])
def test_a_setting_that_would_break_every_recipe_is_refused(client, key, bad):
    """2027-01-01: a half-typed salt baseline or model id was stored and used by the next ask."""
    before = db.setting(key)
    assert client.post('/api/settings', json={key: bad}).status_code == 400
    assert db.setting(key) == before


# ── whole vs ground, and reserved slots ──────────────────────────────────────


# ── the pantry and the freezer ───────────────────────────────────────────────


# ── jars being used up ───────────────────────────────────────────────────────


# ── tailnet auto-auth ────────────────────────────────────────────────────────


def test_a_forwarded_header_cannot_forge_a_tailnet_address(public):
    """The bypass this design exists to prevent.

    X-Forwarded-For is set by the caller. If the guard read it, anyone on the
    public internet could claim a tailnet address and walk straight in. Only the
    real TCP peer counts -- and since the peer address is now the ONLY
    credential, this is the single assertion holding the whole door shut.
    """
    for header in ('X-Forwarded-For', 'X-Real-IP', 'X-Client-IP',
                   'Forwarded', 'True-Client-IP'):
        response = public.get('/api/settings', headers={header: '100.101.102.103'},
                              environ_base={'REMOTE_ADDR': '203.0.113.9'})
        assert response.status_code == 401, f'{header} forged a tailnet address'


# ── bowls: what gets mixed now, and what waits ───────────────────────────────


# ── local config: the gitignored .env ────────────────────────────────────────


# ── fridge shelf and packed small racks ──────────────────────────────────────


# ── colour scheme ────────────────────────────────────────────────────────────


# ── slugs and items ──────────────────────────────────────────────────────────


def test_slugs_backfill_an_old_database_without_touching_it_again():
    meta = {'query': 'x', 'model': 'test'}
    first = db.save_recipe({'title': 'Beef Tibs'}, meta)
    second = db.save_recipe({'title': 'Beef Tibs'}, meta)
    db.execute('DROP INDEX idx_recipes_slug')
    db.execute('ALTER TABLE recipes DROP COLUMN slug')

    db.ensure_schema()
    assert [db.recipe(i)['slug'] for i in (first, second)] == ['beef-tibs', 'beef-tibs-2']
    # A link already sent must survive a renamed recipe and the next boot.
    db.execute("UPDATE recipes SET title = 'Renamed' WHERE id = ?", (first,))
    db.ensure_schema()
    assert db.recipe(first)['slug'] == 'beef-tibs'
    assert db.recipe(first)['payload']['title'] == 'Beef Tibs'


# ── pans and pictures ────────────────────────────────────────────────────────


def _photo_bytes(colour='red'):
    from PIL import Image
    image = Image.new('RGB', (80, 40), colour)
    exif = Image.Exif()
    exif[0x010F] = 'PhoneMaker'                 # camera make
    exif[0x0112] = 6                            # held sideways
    exif[0x8825] = {2: (43.0, 39.0, 0.0)}       # GPS
    out = io.BytesIO()
    image.save(out, 'JPEG', exif=exif.tobytes(), comment=b'secret note')
    return out.getvalue()


def test_a_photo_is_saved_upright_and_without_what_the_phone_wrote_into_it():
    from PIL import Image
    photos.save(7, _photo_bytes())
    with Image.open(photos.folder() / '7.jpg') as saved:
        assert saved.size == (40, 80)
        assert not dict(saved.getexif())
        assert 'comment' not in saved.info
    assert b'PhoneMaker' not in (photos.folder() / '7.jpg').read_bytes()
    assert (photos.folder() / '7.thumb.jpg').is_file()


def test_replacing_or_removing_a_photo_keeps_the_old_one():
    photos.save(7, _photo_bytes('red'))
    first = (photos.folder() / '7.jpg').read_bytes()
    photos.save(7, _photo_bytes('blue'))
    second = (photos.folder() / '7.jpg').read_bytes()
    photos.remove(7)
    assert photos.url(7) is None
    kept = [p.read_bytes() for p in (photos.folder() / 'old').glob('*-7.jpg')]
    assert sorted(kept) == sorted([first, second])


def test_a_file_that_is_not_a_photo_leaves_the_old_one_alone():
    photos.save(7, _photo_bytes())
    before = (photos.folder() / '7.jpg').read_bytes()
    with pytest.raises(ValueError):
        photos.save(7, b'not a picture')
    assert (photos.folder() / '7.jpg').read_bytes() == before


def test_strangers_can_see_a_photo_and_cannot_change_it(client, public, monkeypatch):
    monkeypatch.setattr(db.config, 'PUBLIC_ORIGIN', 'https://example.test')
    recipe_id = db.save_recipe({'title': 'Lamb Stew', 'protein': 'lamb'}, {})
    path = f'/api/recipes/{recipe_id}/photo'

    assert public.post(path, data=_photo_bytes(), content_type='image/jpeg').status_code == 401
    # A form post is what another web page could make the owner's browser send.
    assert client.post(path, data={'file': (io.BytesIO(_photo_bytes()), 'a.jpg')}).status_code == 415
    assert client.post(path, data=_photo_bytes(), content_type='image/jpeg').status_code == 200

    assert public.delete(path).status_code == 401
    for url in (path, '/api/recipes/lamb-stew/photo?size=thumb'):
        assert public.get(url).status_code == 200
    assert public.head(path).status_code == 200
    assert public.get('/api/recipes/lamb-stew').get_json()['photo'].startswith(path)
    if (db.config.FRONTEND_DIST / 'index.html').is_file():
        page = public.get('/recipe/lamb-stew').get_data(as_text=True)
        assert f'content="https://example.test{path}?v=' in page

    # A stranger still downloading must not stop the owner taking it down.
    slow = public.get(path, buffered=False)
    assert client.delete(path).status_code == 200
    slow.close()
    assert public.get(path).status_code == 404


def test_a_web_path_never_reaches_the_disk_outside_the_built_app(public, monkeypatch, tmp_path):
    """Security, 2026-12-22: `/C:/...` or `/\\\\host\\share` replaced the base folder, so a visitor
    could test for any file and make Windows offer its password hash to a share they own."""
    dist = tmp_path / 'dist'
    dist.mkdir()
    (dist / 'index.html').write_text('app page')
    (dist / 'app.js').write_text('asset')
    outside = tmp_path / 'outside.txt'
    outside.write_text('x')
    monkeypatch.setattr(config, 'FRONTEND_DIST', dist)
    checked = []
    real = os.path.isfile
    monkeypatch.setattr(os.path, 'isfile', lambda p: checked.append(str(p)) or real(p))
    monkeypatch.setattr(Path, 'is_file', lambda self: checked.append(str(self)) or real(self))
    for path in (outside.as_posix(), '%5C%5Chost.invalid%5Cshare%5Cx', '..%5Coutside.txt'):
        assert public.get('/' + path).data == b'app page', path
    assert [p for p in checked if 'outside' in p or 'host.invalid' in p] == []
    assert public.get('/app.js').data == b'asset'
