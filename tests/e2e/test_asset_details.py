"""The asset library shows the newest asset report, and clicking an asset opens its details in a dialog."""

import json
import re
import shlex
import shutil
import subprocess

import cv2
import numpy as np
import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import BUILD, Backend, poll
from tests.fixtures.bc7_dds import create_bc7_dds

pytestmark = pytest.mark.e2e


@pytest.fixture
def details_backend(tmp_path, browser):
    gda, game = tmp_path / 'gda', tmp_path / 'resources' / 'example'
    gda.mkdir()
    (game / 'anim').mkdir(parents=True)
    (game / 'banner.dds').write_bytes(create_bc7_dds(8, 4))
    for number in range(3):
        (game / 'anim' / f'spin_{number}.dds').write_bytes(create_bc7_dds(4, 4))
    (game / 'leftover.png').write_bytes(b'not declared')
    (game / 'RssImagesData.json').write_text(json.dumps({'images': [
        {'id': 'BANNER', 'path': 'banner.dds'}, {'id': 'GONE', 'path': 'gone.dds'}]}, indent=2))
    (game / 'RssImagesSeqData.json').write_text(json.dumps({'imagesSeq': [
        {'id': 'SPIN', 'frameTime': 40, 'loopCount': 0, 'frames': [{'path': 'anim/spin_{0-2}.dds'}],
         'language': 'en', 'resolution': '1920x1080'}]}, indent=2))
    home = tmp_path / 'app'
    home.mkdir()
    entry = {'id': 'example', 'game_name': 'Example', 'gda_path': str(gda), 'game_path': str(game)}
    (home / 'workspace.json').write_text(json.dumps({'workspaces': [entry], 'defaultWorkspace': 'example'}))
    server = Backend(home)
    yield server, game
    server.stop()


def test_library_shows_the_generated_asset_report_and_opens_an_asset_in_a_dialog(new_context, details_backend):
    backend, game = details_backend
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    expect(page.get_by_role('heading', name='No asset report yet')).to_be_visible()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    expect(page.get_by_role('status')).to_contain_text('Asset report generated: 4 assets, 1 missing, 0 invalid, 1 supplementary.')
    # The banner, the missing image, the sequence as one asset, and the file that nothing declares.
    expect(page.locator('.asset-card')).to_have_count(4)
    filters = page.get_by_role('group', name='Filter by status')
    expect(filters.get_by_role('button')).to_have_text(['All 4', 'Available 2', 'Missing 1', 'Invalid 0', 'Supplementary 1'])
    spin = page.locator('.asset-card').filter(has_text='SPIN')
    expect(spin).to_contain_text('3 frames · 40 ms · loops forever')
    expect(spin).to_contain_text('ImageSequence SPIN · RssImagesSeqData.json:9')
    filters.get_by_role('button', name='Missing 1').click()
    expect(page.locator('.asset-card')).to_have_count(1)
    expect(page.locator('.asset-card')).to_contain_text('Image GONE · RssImagesData.json:9')
    filters.get_by_role('button', name='All 4').click()
    BUILD.mkdir(exist_ok=True)
    page.screenshot(path=str(BUILD / 'asset-library-desktop.png'))

    page.get_by_role('button', name='Inspect banner.dds', exact=True).click()
    details = page.get_by_role('dialog', name='banner.dds')
    expect(details.get_by_text('Loaded by the game.')).to_be_visible()
    expect(details.locator('.details-declaration')).to_have_text(['RssImagesData.json:5Image'])
    expect(details.get_by_role('region', name='Resource Key', exact=True)).to_contain_text('BANNER')
    expect(details.get_by_role('row').filter(has_text='Resolution')).to_have_text('Resolution8 × 4')
    asset_type = details.get_by_role('region', name='Asset type')
    expect(asset_type.get_by_text('Language')).to_have_count(0)
    expect(asset_type.get_by_text('Resolution')).to_have_count(0)
    poll(lambda: details.get_by_role('img', name='banner.dds preview', exact=True).evaluate('image => image.naturalWidth'), 8)
    # The game path is shown relative to the game folder, with the full path as its tooltip.
    expect(details.locator('.details-path .details-code')).to_have_text('banner.dds')
    expect(details.locator('.details-path .details-code')).to_have_attribute('title', str(game / 'banner.dds'))
    page.screenshot(path=str(BUILD / 'asset-details-desktop.png'))
    page.keyboard.press('Escape')
    expect(page.get_by_role('dialog')).to_have_count(0)

    # A sequence lists its frames in the dialog.
    spin.locator('.asset-hit-target').click()
    details = page.get_by_role('dialog', name='spin_{0-2}.dds')
    asset_type = details.get_by_role('region', name='Asset type')
    expect(asset_type.get_by_text('Language en', exact=True)).to_be_visible()
    expect(asset_type.get_by_text('Resolution 1920x1080', exact=True)).to_be_visible()
    expect(details.locator('.details-frames tbody tr')).to_have_count(3)
    expect(details.get_by_role('row', name='Files 3 of 3 found')).to_be_visible()
    expect(details.get_by_role('button', name='Close', exact=True)).to_have_count(0)
    details.get_by_role('button', name='Close dialog', exact=True).click()
    expect(details).to_have_count(0)
    assert errors == []


def test_the_sidebar_lists_images_and_image_sequences_apart(new_context, details_backend):
    backend, _game = details_backend
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    expect(page.locator('.asset-card')).to_have_count(4)
    navigation = page.get_by_role('navigation', name='Main navigation')
    # The banner, the missing image and the file that nothing declares are images; SPIN is an image sequence.
    images, sequences = (navigation.get_by_role('button', name=name, exact=True) for name in ('Images', 'ImagesSeq'))
    expect(images).to_contain_text('3')
    expect(sequences).to_contain_text('1')
    expect(navigation.get_by_role('button', name='Textures', exact=True)).to_have_count(0)
    sequences.click()
    expect(sequences).to_have_attribute('aria-current', 'page')
    expect(page.locator('.asset-card')).to_have_count(1)
    expect(page.locator('.asset-card')).to_contain_text('SPIN')
    images.click()
    expect(page.locator('.asset-card')).to_have_count(3)
    expect(page.locator('.asset-card').filter(has_text='SPIN')).to_have_count(0)
    assert errors == []


@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='making a movie needs FFmpeg')
@pytest.mark.parametrize(('alpha_layout', 'encoded_size'), [('valpha-top', (4, 8)), ('halpha-left', (8, 4))])
def test_make_movie_uses_the_entered_frame_rate_and_alpha_layout(new_context, details_backend, alpha_layout, encoded_size):
    backend, game = details_backend
    descriptor = game / 'RssMoviesData.json'
    descriptor.write_text('{"movies": []}')
    context = new_context()
    context.grant_permissions(['clipboard-read', 'clipboard-write'], origin=backend.url)
    page = context.new_page()
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.locator('.asset-card').filter(has_text='SPIN').locator('.asset-hit-target').click()
    expect(page.get_by_role('button', name='Move', exact=True)).to_be_visible()
    page.get_by_role('button', name='Make movie', exact=True).click()
    dialog = page.get_by_role('dialog', name='Make a movie of SPIN')
    expect(dialog.get_by_role('button', name='Cancel', exact=True)).to_have_count(0)
    page.keyboard.press('Escape')
    expect(dialog).to_have_count(0)
    page.get_by_role('button', name='Make movie', exact=True).click()
    facts = dialog.locator('dl[aria-label="Source sequence parameters"]')
    expect(facts.locator('dt')).to_have_text(['frameTime', 'loopCount', 'loopTo', 'language', 'resolution'])
    expect(facts.locator('dd')).to_have_text(['40', '0', 'null', 'en', '1920x1080'])
    assert facts.evaluate('''list => {
        const first = list.firstElementChild.getBoundingClientRect();
        const last = list.lastElementChild.getBoundingClientRect();
        const box = list.getBoundingClientRect();
        return Math.abs(first.left + last.right - box.left - box.right) < 1;
    }''')
    popup = dialog.locator('.movie-dialog')
    expect(popup).to_have_css('width', '780px')
    viewport = page.viewport_size
    page.set_viewport_size({'width': 600, 'height': 800})
    assert popup.evaluate('popup => popup.getBoundingClientRect().right < window.innerWidth')
    page.set_viewport_size(viewport)
    fps = dialog.get_by_label('Frames per second', exact=True)
    crf = dialog.get_by_label('CRF', exact=True)
    gop = dialog.get_by_label('Keyframe interval', exact=True)
    interval = dialog.locator('#movie-gop-hint')
    submit = dialog.get_by_role('button', name='Make movie', exact=True)
    expect(fps).to_have_value('25')
    frame_time = dialog.locator('#movie-output-frame-time')
    expect(frame_time).to_have_text('Output frame time 40 ms · output duration 0.12 s')
    commands = dialog.get_by_role('region', name='FFmpeg Command')
    live = commands.locator('pre')
    expect(commands.locator('pre')).to_have_count(1)
    expect(commands.locator('p')).to_have_count(0)
    expect(live).to_have_css('white-space', 'pre')
    expect(live).to_contain_text('-f rawvideo -pix_fmt rgb24 -s 4x4')
    expect(live).to_contain_text('-framerate 1000/40 -i pipe:0')
    expect(crf).to_have_value('23')
    quality = dialog.locator('#movie-quality-note')
    expect(quality).to_have_text('Very good quality')
    expect(quality).to_have_css('text-transform', 'lowercase')
    expect(dialog.get_by_text('Quality guide', exact=True)).to_have_count(0)
    expect(live).to_contain_text('-crf 23 -pix_fmt yuv420p')
    expect(gop).to_have_value('250')
    expect(gop).not_to_have_attribute('list', re.compile('.+'))
    expect(live).to_contain_text('-g 250')
    gop.fill('25')
    expect(interval).to_have_text('I-frame every 1 second or sooner')
    fps.fill('50')
    expect(frame_time).to_have_text('Output frame time 20 ms · output duration 0.06 s')
    expect(interval).to_have_text('I-frame every 0.5 seconds or sooner')
    crf.select_option('0')
    expect(quality).to_contain_text('Lossless after YUV 4:2:0 conversion')
    crf.select_option('28')
    expect(quality).to_have_text('Visible compression')
    crf.select_option('31')
    expect(quality).to_have_text('Low quality.')
    crf.select_option('18')
    expect(quality).to_have_text('Nearly indistinguishable from the original')
    expect(live).to_contain_text('-crf 18 -pix_fmt yuv420p')
    fps.fill('0')
    expect(submit).to_be_disabled()
    expect(frame_time).to_have_count(0)
    fps.fill('29.97')
    gop.fill('2.5')
    expect(submit).to_be_disabled()
    gop.fill('0')
    expect(interval).to_have_text('I-frame every frame')
    gop.fill('30')
    expect(interval).to_have_text('I-frame every 1.001 seconds or sooner')
    expect(live).to_contain_text('-g 30')
    format_menu = dialog.get_by_label('Format', exact=True)
    expect(format_menu.locator('option')).to_have_text([
        'valpha (alpha below)', 'valpha-top (alpha above)', 'halpha (alpha on the right)',
        'halpha-left (alpha on the left)', 'halpha-rotated (alpha turned, on the right)', 'Opaque (over black)',
    ])
    format_menu.select_option(alpha_layout)
    format_note = dialog.get_by_text('Native playback requires renderer support', exact=False)
    expect(format_note).to_be_visible()
    expect(format_note).to_have_css('text-transform', 'lowercase')
    gaps = dialog.locator('.movie-field-note').evaluate_all('''notes => notes.map(note =>
        note.getBoundingClientRect().top - note.previousElementSibling.getBoundingClientRect().bottom
    )''')
    assert gaps == pytest.approx([4, 4, 4, 4, 4], abs=0.5)
    path_field = dialog.get_by_label('Path', exact=True)
    expect(path_field).to_have_value(re.compile(r'-rgba\.mov$'))
    expect(live).to_contain_text(f'-s {encoded_size[0]}x{encoded_size[1]}')
    expect(live).to_contain_text('-framerate 29.97 -i pipe:0')
    suggested_path = path_field.input_value()
    long_path = "m/Splash/Completed/it/Long output name for the completed image sequence take one's preview.mp4"
    path_field.fill(long_path)
    expect(live).to_contain_text('-movflags +faststart -f mp4')
    assert live.evaluate('pre => pre.scrollWidth > pre.clientWidth')
    command = live.text_content()
    lines = command.splitlines()
    assert all(line.endswith(' \\') for line in lines[:-1])
    assert shlex.split(lines[-1]) == [long_path]
    entry = dialog.get_by_role('region', name='RssMoviesData.json · movies')
    entry_json = entry.locator('pre').text_content()
    entry.get_by_role('button', name='Copy movie entry JSON').click()
    poll(lambda: page.evaluate('navigator.clipboard.readText()'), entry_json)
    assert json.loads(entry_json) == {'id': 'ANIM_SPIN_MOVIE', 'path': long_path, 'movieFormat': alpha_layout,
                                       'resolution': '1920x1080', 'language': 'en'}
    commands.get_by_role('button', name='Copy FFmpeg command').click()
    poll(lambda: page.evaluate('navigator.clipboard.readText()'), command)
    path_field.fill(suggested_path)
    expect(live).to_contain_text('-movflags +faststart -f mov')
    assert live.text_content().splitlines()[-1].strip() == suggested_path
    with page.expect_request(lambda request: request.method == 'POST' and request.url.endswith('/api/asset-report/movie')) as sent:
        submit.click()
    submitted = sent.value.post_data_json
    assert (submitted['encoder'], submitted['quality'], submitted['gopSize']) == ('h264', 18, 30)
    expect(dialog).to_have_count(0)
    details = page.get_by_role('dialog', name=re.compile(r'-rgba\.mov$'))
    expect(details.get_by_role('row', name='Frame rate 29.97 frames per second')).to_be_visible()
    assert json.loads(descriptor.read_text())['movies'][0]['movieFormat'] == alpha_layout
    if page.evaluate('''document.createElement('video').canPlayType('video/mp4; codecs="avc1.640028"')'''):
        canvas = details.get_by_role('img', name=re.compile(r'with its alpha$'))
        details.get_by_role('button', name='As encoded').click()
        video = details.locator('video')
        expect(video).to_have_js_property('videoWidth', encoded_size[0])
        expect(video).to_have_js_property('videoHeight', encoded_size[1])
        expect(canvas).to_be_hidden()
        video.evaluate('video => video.play()')
        page.evaluate('''() => {
            const context = CanvasRenderingContext2D.prototype;
            const draw = context.drawImage;
            const write = context.putImageData;
            let videoReads = 0;
            window.previewVideoReads = [];
            context.drawImage = function (source, ...args) {
                if (source instanceof HTMLVideoElement) videoReads++;
                return draw.call(this, source, ...args);
            };
            context.putImageData = function (...args) {
                if (this.canvas.matches('.movie-preview canvas')) {
                    window.previewVideoReads.push(videoReads);
                    videoReads = 0;
                }
                return write.apply(this, args);
            };
        }''')
        details.get_by_role('button', name='With alpha').click()
        expect(canvas).to_have_js_property('height', 4)
        poll(lambda: canvas.evaluate('''canvas => {
            const [r, g, b, a] = canvas.getContext('2d').getImageData(2, 2, 1, 1).data;
            return r > 200 && g < 60 && b < 60 && a > 200;
        }'''), True)
        video.evaluate('video => { video.pause(); video.currentTime = video.currentTime < 0.05 ? 0.075 : 0.025; }')
        poll(lambda: page.evaluate('window.previewVideoReads.length > 0'), True)
        reads = page.evaluate('window.previewVideoReads')
        assert reads and all(count == 1 for count in reads)
        preview = details.get_by_role('group', name='Movie preview')
        video.evaluate('video => { video.pause(); video.currentTime = 0; }')
        for key, frame in [('ArrowRight', 1), ('ArrowRight', 2), ('ArrowRight', 2), ('ArrowLeft', 1), ('ArrowLeft', 0)]:
            preview.press(key)
            poll(lambda: video.evaluate('video => Math.floor(video.currentTime * 29.97)'), frame)
        expect(video).to_have_js_property('paused', True)
        slider = details.get_by_role('slider', name='Position')
        for key, frame in [('ArrowRight', 2), ('ArrowLeft', 0)]:
            page.keyboard.down(key)
            try:
                poll(lambda: int(float(slider.input_value()) * 29.97), frame)
            finally:
                page.keyboard.up(key)
        page.keyboard.down('Space')
        try:
            expect(video).to_have_js_property('paused', False)
            page.keyboard.down('Space')
            expect(video).to_have_js_property('paused', False)
        finally:
            page.keyboard.up('Space')
        preview.press('Space')
        expect(video).to_have_js_property('paused', True)



@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='making a movie needs FFmpeg')
def test_make_movie_scales_the_picture_to_the_entered_size(new_context, details_backend):
    backend, game = details_backend
    (game / 'RssMoviesData.json').write_text('{"movies": []}')
    page = new_context().new_page()
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.locator('.asset-card').filter(has_text='SPIN').locator('.asset-hit-target').click()
    page.get_by_role('button', name='Make movie', exact=True).click()
    dialog = page.get_by_role('dialog', name='Make a movie of SPIN')
    width = dialog.get_by_label('Width in pixels', exact=True)
    height = dialog.get_by_label('Height in pixels', exact=True)
    note = dialog.locator('#movie-size-note')
    restore = dialog.get_by_role('button', name='Use the source size', exact=True)
    live = dialog.get_by_role('region', name='FFmpeg Command').locator('pre')
    expect(width).to_have_value('4')
    expect(height).to_have_value('4')
    expect(note).to_have_text('The source size')
    expect(restore).to_be_disabled()
    dialog.get_by_label('Format', exact=True).select_option('valpha')
    width.fill('10')
    expect(height).to_have_value('10')
    expect(note).to_have_text('Scaled from 4 × 4')
    expect(live).to_contain_text('-s 10x20')
    width.fill('5')
    # The other side is rounded to an even number; the odd one entered is padded.
    expect(height).to_have_value('6')
    expect(note).to_contain_text('an odd size gets a transparent column or row')
    expect(live).to_contain_text('-s 6x12')
    restore.click()
    expect(width).to_have_value('4')
    expect(height).to_have_value('4')
    expect(live).to_contain_text('-s 4x8')
    dialog.get_by_label('Keep the aspect ratio', exact=True).uncheck()
    width.fill('8')
    expect(height).to_have_value('4')
    height.fill('6')
    expect(width).to_have_value('8')
    expect(live).to_contain_text('-s 8x12')
    submit = dialog.get_by_role('button', name='Make movie', exact=True)
    height.fill('0')
    expect(submit).to_be_disabled()
    expect(dialog.locator('.movie-problems')).to_contain_text('Enter a whole width and height from 1 to')
    height.fill('6')
    with page.expect_request(lambda request: request.method == 'POST' and request.url.endswith('/api/asset-report/movie')) as sent:
        submit.click()
    submitted = sent.value.post_data_json
    assert submitted['width'] == 8 and submitted['height'] == 6
    expect(dialog).to_have_count(0)
    capture = cv2.VideoCapture(str(next((game / 'm').rglob('*.mov'))))
    assert (capture.get(cv2.CAP_PROP_FRAME_WIDTH), capture.get(cv2.CAP_PROP_FRAME_HEIGHT)) == (8, 12)
    capture.release()

@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='making a movie needs FFmpeg')
def test_make_movie_declares_a_key_for_each_resolution_and_language_of_its_frames(new_context, details_backend):
    backend, game = details_backend
    descriptor = game / 'RssMoviesData.json'
    descriptor.write_text('{"movies": []}')
    (game / 'anim' / 'it').mkdir()
    for number in range(3):
        (game / 'anim' / 'it' / f'spin_it_{number}.dds').write_bytes(create_bc7_dds(4, 4))
    data = json.loads((game / 'RssImagesSeqData.json').read_text())
    data['imagesSeq'] += [
        {**data['imagesSeq'][0], 'resolution': '1920x1200'},
        {'id': 'SPIN', 'frameTime': 40, 'loopCount': 0, 'frames': [{'path': 'anim/it/spin_it_{0-2}.dds'}], 'language': 'it'},
    ]
    (game / 'RssImagesSeqData.json').write_text(json.dumps(data, indent=2))
    page = new_context().new_page()
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    expect(page.get_by_role('status')).to_contain_text('Asset report generated')
    page.get_by_role('status').get_by_role('button').click()
    spins = page.locator('.asset-card').filter(has_text='SPIN').filter(has_text='spin_{0-2}')
    expect(spins).to_have_count(2)
    resolutions = set()
    for spin in spins.all():
        spin.locator('.asset-hit-target').click()
        details = page.get_by_role('dialog', name='spin_{0-2}.dds')
        asset_type = details.get_by_role('region', name='Asset type')
        expect(asset_type.get_by_text('Language en', exact=True)).to_be_visible()
        resolutions.add(asset_type.get_by_text('Resolution', exact=False).inner_text().strip())
        details.get_by_role('button', name='Close dialog', exact=True).click()
    assert resolutions == {'Resolution 1920x1080', 'Resolution 1920x1200'}
    spins.first.locator('.asset-hit-target').click()
    page.get_by_role('button', name='Make movie', exact=True).click()
    dialog = page.get_by_role('dialog', name='Make a movie of SPIN')
    expect(dialog.locator('#movie-path-variants')).to_have_text('Declared for en 1920x1080, en 1920x1200')
    source_facts = dialog.locator('dl[aria-label="Source sequence parameters"]')
    expect(source_facts.locator('dd')).to_have_text(['40', '0', 'null', 'en', '1920x1080, 1920x1200'])
    expect(dialog.get_by_label('Path 2', exact=True)).to_have_count(0)
    expect(dialog.locator('#movie-entry-heading')).to_have_text('RssMoviesData.json · movies · 2 entries')
    BUILD.mkdir(exist_ok=True)
    page.screenshot(path=str(BUILD / 'make-movie-variants.png'))
    dialog.get_by_role('button', name='Make movie', exact=True).click()
    expect(dialog).to_have_count(0)
    movies = json.loads(descriptor.read_text())['movies']
    assert [(movie['path'], movie.get('language'), movie.get('resolution')) for movie in movies] == [
        ('m/anim/spin.mov', 'en', '1920x1080'), ('m/anim/spin.mov', 'en', '1920x1200')]
    assert not (game / 'm' / 'anim' / 'it').exists()
    details = page.get_by_role('dialog', name='spin.mov', exact=True)
    asset_type = details.get_by_role('region', name='Asset type')
    expect(asset_type.get_by_text('Language en', exact=True)).to_be_visible()
    expect(asset_type.get_by_text('Resolution 1920x1080, 1920x1200', exact=True)).to_be_visible()
    details.get_by_role('button', name='Make movie', exact=True).click()
    facts = page.get_by_role('dialog', name='Recreate spin.mov').locator('dl[aria-label="Current movie parameters"]')
    expect(facts.locator('dt')).to_have_text(['current size', 'frames', 'FPS', 'language', 'resolution'])
    expect(facts.locator('dd')).to_have_text(['4 × 4', '3', '25', 'en', '1920x1080, 1920x1200'])


def test_make_movie_of_a_movie_can_keep_or_remove_its_packed_alpha(new_context, details_backend):
    backend, game = details_backend
    descriptor = game / 'RssMoviesData.json'
    descriptor.write_text('{"movies": []}')
    page = new_context().new_page()
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.locator('.asset-card').filter(has_text='SPIN').locator('.asset-hit-target').click()
    page.get_by_role('button', name='Make movie', exact=True).click()
    creation = page.get_by_role('dialog', name='Make a movie of SPIN')
    creation.get_by_label('Format', exact=True).select_option('valpha')
    creation.get_by_role('button', name='Make movie', exact=True).click()
    details = page.get_by_role('dialog', name=re.compile(r'\.mov$'))
    expect(details.get_by_role('row', name='Frame rate 25 frames per second')).to_be_visible()
    declared = descriptor.read_text()

    details.get_by_role('button', name='Make movie', exact=True).click()
    dialog = page.get_by_role('dialog', name=re.compile('^Recreate '))
    dialog.get_by_role('button', name='Close dialog', exact=True).click()
    expect(dialog).to_have_count(0)
    details.get_by_role('button', name='Make movie', exact=True).click()
    expect(dialog.get_by_label('Source', exact=True).locator('option:checked')).to_contain_text('SPIN (3 frames)')
    expect(dialog.get_by_label('RSS key')).to_have_count(0)
    expect(dialog.get_by_label('Path', exact=True)).to_have_value('m/anim/spin-rgba.mov')
    expect(dialog.get_by_role('button', name="Use the movie's path")).to_be_disabled()
    expect(dialog.get_by_label('Format', exact=True)).to_have_value('valpha')
    dialog.get_by_label('Source', exact=True).select_option(label="This movie's own frames")
    expect(dialog.get_by_text('loses some quality')).to_be_visible()
    dialog.get_by_label('Frames per second', exact=True).fill('10')
    expect(dialog.locator('#movie-output-frame-time')).to_have_text('Output frame time 100 ms · output duration 0.3 s')
    BUILD.mkdir(exist_ok=True)
    page.screenshot(path=str(BUILD / 'recreate-movie.png'))
    dialog.get_by_role('button', name='Make movie', exact=True).click()
    expect(dialog).to_have_count(0)
    expect(details.get_by_role('row', name='Frame rate 10 frames per second')).to_be_visible()
    assert descriptor.read_text() == declared

    details.get_by_role('button', name='Make movie', exact=True).click()
    dialog.get_by_label('Source', exact=True).select_option(label="This movie's own frames")
    expect(dialog.get_by_text('loses some quality')).to_be_visible()
    dialog.get_by_label('Format', exact=True).select_option(label='Opaque (over black)')
    expect(dialog.locator('.movie-command-preview')).to_contain_text('-s 4x4')
    dialog.get_by_role('button', name='Make movie', exact=True).click()
    expect(dialog).to_have_count(0)
    expect(details.get_by_role('row', name='Frame size 4 × 4')).to_be_visible()
    expect(details.get_by_role('button', name='As encoded')).to_have_count(0)
    assert json.loads(descriptor.read_text())['movies'] == [
        {key: value for key, value in entry.items() if key != 'movieFormat'} for entry in json.loads(declared)['movies']]



@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='making a movie needs FFmpeg')
def test_make_movie_with_mpeg2_and_a_rotated_mask(new_context, details_backend):
    backend, game = details_backend
    descriptor = game / 'RssMoviesData.json'
    descriptor.write_text('{"movies": []}')
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.locator('.asset-card').filter(has_text='SPIN').locator('.asset-hit-target').click()
    page.get_by_role('button', name='Make movie', exact=True).click()
    dialog = page.get_by_role('dialog', name='Make a movie of SPIN')
    encoder = dialog.get_by_label('Encoder', exact=True)
    path = dialog.get_by_label('Path', exact=True)
    gop = dialog.get_by_label('Keyframe interval', exact=True)
    live = dialog.get_by_role('region', name='FFmpeg Command').locator('pre')
    expect(encoder.locator('option')).to_have_text(['H.264 (.mov, .mp4)', 'H.265 / HEVC (.mov, .mp4)', 'MPEG-2 (.mpg)',
                                                    'MPEG-4 Part 2 (.mp4, .mov, .avi)'])
    expect(encoder).to_have_value('h264')
    expect(path).to_have_value(re.compile(r'\.mov$'))
    encoder.select_option('mpeg2')
    # The encoder brings its file type, its quantizer with its default, and its keyframe interval.
    expect(path).to_have_value(re.compile(r'/spin\.mpg$'))
    quality = dialog.get_by_label('Quality (q:v)', exact=True)
    expect(quality).to_have_value('2')
    expect(dialog.locator('#movie-quality-note')).to_have_text('Nearly indistinguishable from the original')
    expect(gop).to_have_value('25')
    expect(live).to_contain_text('-c:v mpeg2video -bf 0 -maxrate 16M -bufsize 8M -force_fps')
    expect(live).to_contain_text('-q:v 2 -pix_fmt yuv420p -g 25')
    expect(live).to_contain_text('-f mpeg')
    expect(live).not_to_contain_text('-movflags')
    # 1000 / 40 is a rate MPEG-2 stores; 23.81 is not, and 24000 / 1001 is the nearest that is.
    expect(dialog.locator('#movie-mpeg2-rate')).to_have_count(0)
    dialog.get_by_label('Frames per second', exact=True).fill('23.81')
    expect(dialog.locator('#movie-mpeg2-rate')).to_have_text('MPEG-2 stores 23.976 fps, the nearest rate it can, with every frame')
    expect(dialog.locator('#movie-output-frame-time')).to_have_text('Output frame time 41.708 ms · output duration 0.125 s')
    expect(live).to_contain_text('-framerate 24000/1001 -i pipe:0')
    quality.select_option('8')
    expect(dialog.locator('#movie-quality-note')).to_have_text('Visible compression')

    dialog.get_by_label('Format', exact=True).select_option('halpha-rotated')
    expect(path).to_have_value(re.compile(r'/spin-rgba\.mpg$'))
    mask = dialog.get_by_label('Mask width', exact=True)
    # The mask turned a quarter keeps its aspect ratio at the picture's height: 4 × 4 / 4.
    expect(mask).to_have_value('4')
    expect(live).to_contain_text('-s 8x4')
    dialog.get_by_label('Width in pixels', exact=True).fill('32')
    expect(dialog.get_by_label('Height in pixels', exact=True)).to_have_value('32')
    expect(mask).to_have_value('32')
    expect(live).to_contain_text('-s 64x32')
    submit = dialog.get_by_role('button', name='Make movie', exact=True)
    mask.fill('3')
    expect(submit).to_be_disabled()
    expect(dialog.locator('.movie-problems')).to_contain_text('Enter an even mask width from 2 to 8,192 pixels.')
    mask.fill('16')
    expect(live).to_contain_text('-s 48x32')
    entry = json.loads(dialog.get_by_role('region', name='RssMoviesData.json · movies').locator('pre').text_content())
    assert entry['movieFormat'] == 'halpha-rotated-16'
    with page.expect_request(lambda request: request.method == 'POST' and request.url.endswith('/api/asset-report/movie')) as sent:
        submit.click()
    submitted = sent.value.post_data_json
    assert {key: submitted[key] for key in ('encoder', 'quality', 'gopSize', 'movieFormat', 'fps', 'width', 'height')} == {
        'encoder': 'mpeg2', 'quality': 8, 'gopSize': 25, 'movieFormat': 'halpha-rotated-16', 'fps': 23.81, 'width': 32, 'height': 32}
    expect(dialog).to_have_count(0)
    details = page.get_by_role('dialog', name=re.compile(r'-rgba\.mpg$'))
    expect(details.get_by_role('row', name='Frame rate 23.976 frames per second')).to_be_visible()
    expect(details.get_by_role('row', name='Frames 3')).to_be_visible()
    expect(details.get_by_role('row', name='Frame size 48 × 32, 32 × 32 picture')).to_be_visible()
    assert json.loads(descriptor.read_text())['movies'][0]['movieFormat'] == 'halpha-rotated-16'
    # The browser plays an H.264 copy of the MPEG-2 movie, and composes its picture with the mask turned back.
    canvas = details.get_by_role('img', name=re.compile(r'with its alpha$'))
    details.locator('video').evaluate('video => video.play()')
    expect(canvas).to_have_js_property('width', 32)
    expect(canvas).to_have_js_property('height', 32)
    poll(lambda: canvas.evaluate('''canvas => {
        const [r, g, b, a] = canvas.getContext('2d').getImageData(16, 16, 1, 1).data;
        return r > 200 && g < 60 && b < 60 && a > 200;
    }'''), True)

    details.get_by_role('button', name='Make movie', exact=True).click()
    recreate = page.get_by_role('dialog', name=re.compile('^Recreate '))
    # The movie's encoder and declared mask width are chosen.
    expect(recreate.get_by_label('Encoder', exact=True)).to_have_value('mpeg2')
    expect(recreate.get_by_label('Mask width', exact=True)).to_have_value('16')
    recreate.get_by_role('button', name='Close dialog', exact=True).click()
    assert errors == []



@pytest.mark.skipif(not shutil.which('ffmpeg'), reason='making a movie needs FFmpeg')
def test_remake_a_movie_into_a_new_file_and_see_what_each_field_sets_in_the_command(new_context, details_backend):
    backend, game = details_backend
    descriptor = game / 'RssMoviesData.json'
    descriptor.write_text('{"movies": []}')
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.locator('.asset-card').filter(has_text='SPIN').locator('.asset-hit-target').click()
    page.get_by_role('button', name='Make movie', exact=True).click()
    creation = page.get_by_role('dialog', name='Make a movie of SPIN')
    creation.get_by_label('Format', exact=True).select_option('valpha')
    creation.get_by_role('button', name='Make movie', exact=True).click()
    details = page.get_by_role('dialog', name=re.compile(r'-rgba\.mov$'))
    expect(details.get_by_role('row', name='Frame rate 25 frames per second')).to_be_visible()
    movie = game / 'm' / 'anim' / 'spin-rgba.mov'
    before = movie.read_bytes()

    details.get_by_role('button', name='Make movie', exact=True).click()
    dialog = page.get_by_role('dialog', name=re.compile('^Recreate '))
    dialog.get_by_label('Source', exact=True).select_option(label="This movie's own frames")
    highlighted = dialog.locator('.movie-command-preview .movie-command-focus')
    expect(highlighted).to_have_count(0)
    encoder = dialog.get_by_label('Encoder', exact=True)
    encoder.focus()
    expect(highlighted).to_have_text(['-c:v libx264 -preset medium'])
    # An encoder that does not write the movie's file type makes a new file beside it.
    encoder.select_option('mpeg2')
    expect(highlighted).to_have_text(['-c:v mpeg2video -bf 0 -maxrate 16M -bufsize 8M -force_fps'])
    path = dialog.get_by_label('Path', exact=True)
    relative = path.input_value()
    assert relative.endswith('spin-rgba.mpg')
    expect(dialog.locator('#movie-new-file')).to_have_text(f"A new file: {relative[:-4]}.mov stays")
    move_keys = dialog.get_by_label('Move its RSS keys to the new file', exact=True)
    expect(move_keys).to_be_checked()
    path.focus()
    expect(highlighted).to_have_text(['-f mpeg', relative])
    dialog.get_by_label('Frames per second', exact=True).focus()
    expect(highlighted).to_have_text(['-framerate 25'])
    dialog.get_by_label('Quality (q:v)', exact=True).focus()
    expect(highlighted).to_have_text(['-q:v 2'])
    dialog.get_by_label('Keyframe interval', exact=True).focus()
    expect(highlighted).to_have_text(['-g 25'])
    dialog.get_by_label('Width in pixels', exact=True).focus()
    expect(highlighted).to_have_text(['-s 4x8'])
    dialog.get_by_label('Format', exact=True).select_option('halpha-rotated')
    dialog.get_by_label('Mask width', exact=True).focus()
    expect(highlighted).to_have_text(['-s 8x4'])
    footer = page.locator('.movie-footer')
    expect(footer).to_contain_text('The movie stays. Its RSS keys name the new file and declare halpha-rotated-4')
    # The copied command is the text shown, highlighted or not.
    command = dialog.locator('.movie-command-preview').text_content()
    assert command.startswith('ffmpeg -hide_banner') and command.splitlines()[-1].strip() == relative
    with page.expect_request(lambda request: request.method == 'POST' and request.url.endswith('/api/asset-report/movie-file')) as sent:
        dialog.get_by_role('button', name='Make movie', exact=True).click()
    submitted = sent.value.post_data_json
    assert (submitted['path'], submitted['moveKeys'], submitted['encoder'], submitted['movieFormat']) == (
        relative, True, 'mpeg2', 'halpha-rotated-4')
    expect(dialog).to_have_count(0)
    made = page.get_by_role('dialog', name=re.compile(r'-rgba\.mpg$'))
    expect(made.get_by_role('row', name='Frame size 8 × 4, 4 × 4 picture')).to_be_visible()
    expect(page.get_by_role('status')).to_contain_text(f'Made {relative}.')
    assert movie.read_bytes() == before and (game / relative).is_file()
    assert [(item['path'], item['movieFormat']) for item in json.loads(descriptor.read_text())['movies']] == [
        (relative, 'halpha-rotated-4')]
    assert errors == []

def test_a_rotated_mask_is_composed_the_right_way_round(new_context, details_backend):
    backend, game = details_backend
    if not shutil.which('ffmpeg'):
        pytest.skip('making the movie needs FFmpeg')
    # A 32 × 16 picture opaque only in its top-left quarter, its mask turned and packed as the movie maker packs it, in
    # VP9, which the browser plays as it is.
    from egt_gda_sync.assets.movie_maker import movie_frame
    image = np.zeros((16, 32, 4), np.uint8)
    image[..., 1] = 255
    image[:8, :16, 3] = 255
    packed = movie_frame(image, 'halpha-rotated-8', 32, 16)
    (game / 'm').mkdir()
    subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-nostdin', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
                    '-s', '40x16', '-framerate', '10', '-i', 'pipe:0', '-c:v', 'libvpx-vp9', '-lossless', '1',
                    '-pix_fmt', 'yuv420p', str(game / 'm' / 'turn.webm')], input=packed * 3, check=True)
    (game / 'RssMoviesData.json').write_text(json.dumps({'movies': [
        {'id': 'TURN', 'path': 'm/turn.webm', 'movieFormat': 'halpha-rotated-8'}]}))
    page = new_context().new_page()
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.locator('.asset-card').filter(has_text='TURN').locator('.asset-hit-target').click()
    details = page.get_by_role('dialog', name='turn.webm')
    expect(details.get_by_role('row', name='Frame size 40 × 16, 32 × 16 picture')).to_be_visible()
    canvas = details.get_by_role('img', name=re.compile(r'with its alpha$'))
    expect(canvas).to_have_js_property('width', 32)
    # The alpha of the top-left, top-right, bottom-left and bottom-right quarters, once a frame is composed.
    alphas = """canvas => [[4, 4], [27, 4], [4, 12], [27, 12]].map(([x, y]) =>
        canvas.getContext('2d').getImageData(x, y, 1, 1).data[3] > 127)"""
    poll(lambda: canvas.evaluate(alphas), [True, False, False, False])


def test_an_asset_that_no_descriptor_declares_is_declared_from_its_details(new_context, details_backend):
    backend, game = details_backend
    # Half of the images have a resolution, so a new one starts with it; a language is only suggested.
    (game / 'RssImagesData.json').write_text(json.dumps({'images': [
        {'id': 'BANNER', 'path': 'banner.dds', 'resolution': '1920x1080'}, {'id': 'GONE', 'path': 'gone.dds', 'language': 'en-GB'}]}, indent=2))
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.get_by_role('button', name='Inspect leftover.png', exact=True).click()
    details = page.get_by_role('dialog', name='leftover.png')
    expect(details.locator('.details-type')).to_have_text('Image · PNG')
    expect(details.get_by_text('No JSON descriptor')).to_be_visible()
    details.get_by_role('button', name='Create', exact=True).click()

    declare = page.get_by_role('dialog', name='Create RssKey leftover.png')
    preview = declare.locator('.declare-preview')
    expect(declare.get_by_label('Declare as')).to_have_value('Image')
    expect(declare.locator('.declare-heading')).to_contain_text('RssImagesData.json')
    key = declare.get_by_label('RSS key')
    expect(key).to_have_value('LEFTOVER')
    expect(key).to_be_focused()
    # The part of the entry that the field being edited writes is highlighted.
    expect(preview.locator('.is-focused')).to_have_text(['    "id": "LEFTOVER",'])
    key.fill('BANNER')
    expect(declare.get_by_text('Another Image entry has this key')).to_be_visible()
    key.fill('IMAGE_LEFTOVER')
    resolution = declare.get_by_label('Resolution', exact=True)
    expect(resolution).to_have_value('1920x1080')
    resolution.focus()
    expect(preview.locator('.is-focused')).to_have_text(['    "resolution": "1920x1080"'])
    resolution.select_option(label='Other…')
    declare.get_by_label('Other resolution').fill('1440x900')
    expect(preview).to_contain_text('"resolution": "1440x900"')
    resolution.select_option('1920x1080')
    # The form has every field of the kind; a dropdown's Not specified leaves it out, and another optional one can be removed and added again from the list.
    expect(declare.get_by_label('Add field')).to_have_count(0)
    language = declare.get_by_label('Language', exact=True)
    language.select_option('en-GB')
    language.focus()
    expect(preview.locator('.is-focused')).to_have_text(['    "language": "en-GB"'])
    language.select_option(label='Not specified')
    expect(preview).not_to_contain_text('language')
    declare.get_by_label('Source x').fill('4')
    # Without the image's size there is no default width and height; the empty y is 0.
    expect(declare.get_by_role('button', name='Create', exact=True)).to_be_disabled()
    declare.get_by_label('Source w').fill('10')
    declare.get_by_label('Source h').fill('8')
    expect(declare.get_by_role('button', name='Create', exact=True)).to_be_enabled()
    expect(preview).to_contain_text('"x": 4')
    expect(preview).to_contain_text('"y": 0')
    declare.get_by_role('button', name='Reset Source').click()
    expect(declare.get_by_label('Source x')).to_have_value('')
    expect(declare.get_by_role('button', name='Create', exact=True)).to_be_enabled()
    # A font's characters are groups, each from the list or typed as plain text, and the help shows the characters.
    declare.get_by_label('Declare as').select_option('Font')
    # It starts with the digits and the English letters.
    expect(declare.get_by_label('Characters group 1')).to_have_value('[U+0030-U+0039]')
    expect(declare.get_by_label('Characters group 2')).to_have_value('[U+0041-U+005A]')
    expect(declare.get_by_label('Characters group 3')).to_have_value('[U+0061-U+007A]')
    declare.get_by_role('button', name='Remove group 3').click()
    declare.get_by_role('button', name='Remove group 2').click()
    declare.get_by_role('button', name='Add group').click()
    # A group that another has is not offered again.
    expect(declare.get_by_label('Characters group 2').locator('option[value="[U+0030-U+0039]"]')).to_have_count(0)
    declare.get_by_label('Characters group 2').select_option(label='Other…')
    declare.get_by_label('Other characters, group 2').fill('€$')
    expect(preview).to_contain_text('[U+0030-U+0039][U+0024][U+20AC]')
    expect(declare.locator('.declare-glyphs')).to_have_text('0123456789$€')
    # Escape closes only the dialog on top.
    page.keyboard.press('Escape')
    expect(declare).to_have_count(0)
    expect(details).to_be_visible()
    details.get_by_role('button', name='Create', exact=True).click()
    declare.get_by_label('RSS key').fill('IMAGE_LEFTOVER')
    declare.get_by_role('button', name='Create', exact=True).click()

    expect(page.get_by_role('status')).to_contain_text('Declared IMAGE_LEFTOVER in RssImagesData.json:15.')
    expect(declare).to_have_count(0)
    expect(details.get_by_text('Loaded by the game.')).to_be_visible()
    expect(details.locator('.details-declaration')).to_have_text(['RssImagesData.json:15Image'])
    expect(details.get_by_role('region', name='Resource Key', exact=True)).to_contain_text('IMAGE_LEFTOVER')
    assert json.loads((game / 'RssImagesData.json').read_text())['images'][-1] == {
        'id': 'IMAGE_LEFTOVER', 'path': 'leftover.png', 'resolution': '1920x1080'}
    page.keyboard.press('Escape')
    expect(page.get_by_role('dialog')).to_have_count(0)
    assert errors == []


def test_an_asset_is_removed_after_a_confirmation_with_its_rsskey_and_the_backup_keeps_them(new_context, details_backend):
    backend, game = details_backend
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.get_by_role('button', name='Remove banner.dds', exact=True).click()
    dialog = page.get_by_role('dialog', name='Remove banner.dds?')
    expect(dialog).to_contain_text('Delete this file from the game folder')
    expect(dialog).to_contain_text('Image BANNER · RssImagesData.json')
    # Cancelling changes nothing.
    dialog.get_by_role('button', name='Cancel').click()
    expect(dialog).to_have_count(0)
    assert (game / 'banner.dds').is_file()
    page.get_by_role('button', name='Remove banner.dds', exact=True).click()
    dialog.get_by_role('button', name='Remove', exact=True).click()
    expect(page.get_by_role('status')).to_contain_text('Removed banner.dds: 1 entry and 1 file.')
    expect(dialog).to_have_count(0)
    assert not (game / 'banner.dds').exists()
    assert [item['id'] for item in json.loads((game / 'RssImagesData.json').read_text())['images']] == ['GONE']
    assert errors == []


def test_removing_an_asset_deletes_the_folder_that_it_leaves_empty(new_context, details_backend):
    backend, game = details_backend
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.get_by_role('button', name='Remove spin_{0-2}.dds', exact=True).click()
    dialog = page.get_by_role('dialog', name='Remove spin_{0-2}.dds?')
    expect(dialog).to_contain_text('Delete these 3 files from the game folder')
    expect(dialog).to_contain_text('A folder that this leaves empty is deleted too.')
    dialog.get_by_role('button', name='Remove', exact=True).click()
    expect(page.get_by_role('status')).to_contain_text('Removed spin_{0-2}.dds: 1 entry, 3 files and 1 empty folder.')
    assert not (game / 'anim').exists() and (game / 'banner.dds').is_file()
    assert errors == []


def test_an_asset_whose_rsskey_a_view_uses_is_removed_after_a_second_confirmation_that_links_the_view(new_context, details_backend):
    backend, game = details_backend
    (game / 'v' / '1920x1080').mkdir(parents=True)
    (game / 'v' / '1920x1080' / 'Main.json').write_text(json.dumps({'name': 'MainView', 'elements': [{'id': 'banner', 'type': 'Image', 'rssKey': 'BANNER'}]}))
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.get_by_role('button', name='Remove banner.dds', exact=True).click()
    dialog = page.get_by_role('dialog', name='Remove banner.dds?')
    expect(dialog).to_contain_text('1 view uses it.')
    dialog.get_by_role('button', name='Remove', exact=True).click()
    # A second confirmation lists the views, each opening its details.
    used = page.get_by_role('dialog', name='BANNER is in use')
    expect(used).to_contain_text('This view uses the RssKey of banner.dds. Removing banner.dds leaves it without that resource')
    expect(used).to_contain_text('v/1920x1080/Main.json')
    expect(used).to_contain_text('banner (Image)')
    BUILD.mkdir(exist_ok=True)
    page.screenshot(path=str(BUILD / 'remove-used-asset.png'))
    used.get_by_role('button', name='Back').click()
    expect(dialog).to_be_visible()
    dialog.get_by_role('button', name='Remove', exact=True).click()
    used.get_by_role('button', name='MainView').click()
    expect(page.get_by_role('dialog', name='Main.json')).to_be_visible()
    expect(used).to_have_count(0)
    assert (game / 'banner.dds').is_file()
    page.keyboard.press('Escape')
    # The list layout has the button too.
    page.get_by_role('button', name='List view').click()
    expect(page.locator('tr.asset-row')).to_have_count(5)
    page.locator('tr.asset-row').filter(has_text='banner.dds').get_by_role('button', name='Remove banner.dds', exact=True).click()
    dialog.get_by_role('button', name='Remove', exact=True).click()
    used.get_by_role('button', name='Remove anyway').click()
    expect(page.get_by_role('status')).to_contain_text('Removed banner.dds: 1 entry and 1 file.')
    assert not (game / 'banner.dds').exists()
    # The backup keeps the RssKey with its fields, which restoring it puts back.
    page.get_by_role('navigation', name='Main navigation').get_by_role('button', name='Backups', exact=True).click()
    removal = page.locator('article.backup-operation').first
    expect(removal).to_contain_text('Removed banner.dds: its 1 entry and 1 file')
    removal.get_by_role('button', name='Files').click()
    keys = removal.get_by_role('table', name=re.compile('RssKeys removed'))
    expect(keys).to_contain_text('BANNER')
    expect(keys).to_contain_text('{"path":"banner.dds"}')
    removal.get_by_role('button', name='Restore all').click()
    page.get_by_role('dialog', name=re.compile('Restore')).get_by_role('button', name='Restore', exact=True).click()
    expect(page.get_by_role('status').filter(has_text='Restored')).to_be_visible()
    assert (game / 'banner.dds').is_file()
    assert json.loads((game / 'RssImagesData.json').read_text())['images'][-1] == {'id': 'BANNER', 'path': 'banner.dds'}
    assert errors == []


def test_a_text_file_is_edited_in_its_details_and_saved_into_the_backups(new_context, details_backend):
    backend, game = details_backend
    (game / 'notes.csv').write_text('a,b\r\n1,2\r\n')
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.get_by_role('button', name='Inspect notes.csv', exact=True).click()
    details = page.get_by_role('dialog', name='notes.csv')
    editor = details.get_by_label('Text of notes.csv')
    expect(editor).to_have_value('a,b\n1,2\n')
    expect(details.get_by_role('button', name='Save', exact=True)).to_be_disabled()
    editor.fill('a,b\n1,2\n3,4\n')
    expect(details.get_by_role('status')).to_contain_text('Unsaved changes')
    details.get_by_role('button', name='Revert').click()
    expect(editor).to_have_value('a,b\n1,2\n')
    editor.fill('a,b\n1,2\n3,4\n')
    details.get_by_role('button', name='Save', exact=True).click()
    expect(page.get_by_role('status').filter(has_text='Saved notes.csv.')).to_be_visible()
    assert (game / 'notes.csv').read_bytes() == b'a,b\r\n1,2\r\n3,4\r\n'
    expect(details.get_by_role('status')).to_contain_text('Saved')
    assert errors == []


@pytest.mark.parametrize(('content', 'line'), [
    ('{\n  "count": 1,\n}\n', 3),
    ('{\n  "count": nope\n}', 2),
    ('{\n  "count": 1\n', 3),
    ('', 1),
    ('{\n' + '\n' * 60 + '  "count": nope\n}', 62),
])
def test_invalid_json_highlights_its_line_and_updates_when_edited(new_context, details_backend, content, line):
    backend, game = details_backend
    (game / 'idata').mkdir()
    (game / 'idata' / 'broken.json').write_bytes(content.replace('\n', '\r\n').encode())
    page = new_context().new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(backend.url)
    page.get_by_role('list', name='Workspaces').get_by_role('button', name='Example', exact=True).click()
    page.get_by_role('button', name='Asset library', exact=True).click()
    page.get_by_role('region', name='Workspace summary').get_by_role('button', name='Rescan', exact=True).click()
    page.get_by_role('button', name='Inspect broken.json', exact=True).click()
    details = page.get_by_role('dialog', name='broken.json')
    editor = details.get_by_label('Text of broken.json')
    highlight = details.locator('.text-editor-error-line')
    expect(details.get_by_role('status')).to_contain_text('Not valid JSON:')
    expect(editor).to_have_attribute('aria-invalid', 'true')
    expect(highlight).to_have_attribute('data-line', str(line))
    details.get_by_role('button', name=f'Go to error on line {line}', exact=True).click()
    expect(editor).to_be_focused()
    assert editor.evaluate('el => el.selectionStart') == sum(len(part) + 1 for part in content.split('\n')[:line - 1])
    # The highlight tracks the actual line even after jumping and scrolling a long file.
    geometry = editor.evaluate('''el => {
      const style = getComputedStyle(el);
      const mark = el.parentElement.querySelector('.text-editor-error-line').getBoundingClientRect();
      return {actual: mark.top, expected: el.getBoundingClientRect().top + parseFloat(style.borderTopWidth)
        + parseFloat(style.paddingTop) + (Number(el.parentElement.querySelector('.text-editor-error-line').dataset.line) - 1)
        * parseFloat(style.lineHeight) - el.scrollTop, visible: mark.bottom > el.getBoundingClientRect().top
        && mark.top < el.getBoundingClientRect().bottom};
    }''')
    assert abs(geometry['actual'] - geometry['expected']) < 1
    assert geometry['visible']
    if line > 60:
        editor.evaluate('el => { el.scrollTop += 36; }')
        poll(lambda: highlight.evaluate('el => parseFloat(el.style.top)'),
             8 + (line - 1) * 18 - editor.evaluate('el => el.scrollTop'))
        BUILD.mkdir(exist_ok=True)
        page.screenshot(path=str(BUILD / 'text-editor-error-line.png'))

    editor.fill('{\n\n  "count": nope\n}')
    expect(highlight).to_have_attribute('data-line', '3')
    expect(details.get_by_role('button', name='Save', exact=True)).to_be_disabled()
    editor.fill('{\n  "count": 1\n}')
    expect(highlight).to_have_count(0)
    expect(editor).not_to_have_attribute('aria-invalid', 'true')
    expect(details.get_by_role('button', name='Save', exact=True)).to_be_enabled()
    details.get_by_role('button', name='Revert', exact=True).click()
    expect(editor).to_have_value(content)
    expect(highlight).to_have_attribute('data-line', str(line))
    assert errors == []
