<script setup lang="ts">
import {computed, onMounted, ref, watch} from 'vue';
import {number, plural, splitPath} from '../format';
import {NATIVE_ROTATED_ALPHA, nativeMovieFormat, rotatedMaskWidth} from '../game/engine/GameVideoCtrl/movieAlpha';
import type {MovieEncoder, MovieFormat, MovieOptions, RecreateMovieOptions, ReportAsset} from '../types';
import {busy, copy, createMovie, movieOptions, recreateMovie, recreateMovieOptions} from '../workspace';
import AppModal from './AppModal.vue';

// Make an image sequence into a movie, as the games' win animations were made by hand: its frames encoded by FFmpeg with
// the chosen encoder (H.264, H.265, MPEG-2 or MPEG-4 Part 2) at the chosen frame rate, in a file of the game folder,
// declared in RssMoviesData.json under a new RSS key unless that is unticked.
// Opened for a movie, it recreates the file from an image sequence or the movie's own frames, keeping its path and RSS keys,
// or makes a new file at another path, the movie staying, its RSS keys moving to the new file unless that is unticked.
// Either can scale the picture to another width and height. The command's arguments that the focused field sets are
// highlighted.
const props = defineProps<{ row: ReportAsset }>();
const emit = defineEmits<{ close: [] }>();

// A format's layout: the rotated one is one choice whatever its mask's width, which has its own field.
type Layout = 'valpha' | 'valpha-top' | 'halpha' | 'halpha-left' | 'halpha-rotated' | 'opaque';
const LAYOUTS: Record<Layout, string> = {
  valpha: 'valpha (alpha below)',
  'valpha-top': 'valpha-top (alpha above)',
  halpha: 'halpha (alpha on the right)',
  'halpha-left': 'halpha-left (alpha on the left)',
  'halpha-rotated': 'halpha-rotated (alpha turned, on the right)',
  opaque: 'Opaque (over black)',
};
const layoutOf = (format: MovieFormat): Layout => rotatedMaskWidth(format) === null ? format as Layout : 'halpha-rotated';
// The frame rates that MPEG-2 stores: one of eight, times (n + 1) / (d + 1) for n up to 3 and d up to 31 (mpeg2_rate).
const MPEG2_RATES = (() => {
  const rates = new Map<number, [number, number]>();
  for (const [numerator, denominator] of [[24000, 1001], [24, 1], [25, 1], [30000, 1001], [30, 1], [50, 1], [60000, 1001], [60, 1]]) {
    for (let n = 1; n <= 4; n++) {
      for (let d = 1; d <= 32; d++) {
        const value = numerator * n / (denominator * d);
        const key = Math.round(value * 1e9);
        if (!rates.has(key)) rates.set(key, [numerator * n, denominator * d]);
      }
    }
  }
  return [...rates.values()].sort((a, b) => a[0] / a[1] - b[0] / b[1]);
})();
function gcd(a: number, b: number): number { return b ? gcd(b, a % b) : a; }
// The MPEG-2 rate nearest to rate, the lower of two as near, as a reduced fraction.
function mpeg2Rate(rate: number): [number, number] {
  let best = MPEG2_RATES[0];
  for (const candidate of MPEG2_RATES) {
    if (Math.abs(candidate[0] / candidate[1] - rate) < Math.abs(best[0] / best[1] - rate) - 1e-12) best = candidate;
  }
  const divisor = gcd(best[0], best[1]);
  return [best[0] / divisor, best[1] / divisor];
}
const extensionOf = (path: string) => path.match(/\.[^./]+$/)?.[0].toLowerCase() ?? '';
const listed = (items: string[]) => items.length > 1 ? `${items.slice(0, -1).join(', ')} or ${items.at(-1)}` : items[0] ?? '';
const recreating = props.row.type === 'movie';
// Set for a sequence, and for a movie respectively.
const creation = ref<MovieOptions | null>(null);
const recreation = ref<RecreateMovieOptions | null>(null);
const options = computed(() => creation.value ?? recreation.value);
const sourceResolutions = computed(() => {
  const resolutions = creation.value?.variants.map(variant => variant.resolution ?? 'null') ?? [];
  return [...new Set(resolutions)].join(', ') || (creation.value?.resolution ?? 'null');
});
const source = ref('');
const reading = ref(false);
const loadError = ref('');
const key = ref('');
const path = ref('');
const layout = ref<Layout>('valpha');
// The rotated mask's width: the default follows the picture's size until it is changed, or a declared mask's width.
const maskWidth = ref<number | string>('');
const format = computed<MovieFormat>(() => layout.value === 'halpha-rotated' ? `halpha-rotated-${Number(maskWidth.value)}` : layout.value);
const removingAlpha = computed(() => recreation.value && recreation.value.currentFormat !== 'opaque' && layout.value === 'opaque');
// Alpha that no RSS key declares, found in the frames of the movie being recreated.
const foundAlpha = computed(() => recreation.value?.frameFormat && recreation.value.currentFormat === 'opaque'
  ? recreation.value.frameFormat : null);
const needsNativeSupport = computed(() => ['valpha-top', 'halpha-left', 'halpha-rotated'].includes(layout.value)
  && declaredFormat.value !== NATIVE_ROTATED_ALPHA);
const fps = ref<number | string>('');
const encoder = ref<MovieEncoder>('h264');
const encoderInfo = computed(() => options.value?.encoders.find(item => item.id === encoder.value) ?? options.value?.encoders[0]);
const quality = ref<number | null>(null);
const qualityValues = computed(() => {
  const info = encoderInfo.value;
  return info ? Array.from({length: info.maxQuality - info.minQuality + 1}, (_, index) => info.minQuality + index) : [];
});
const qualityNote = computed(() => {
  const value = quality.value;
  const info = encoderInfo.value;
  if (value === null || !info) return '';
  if (info.quality === 'q:v') {
    if (value <= 2) return 'Nearly indistinguishable from the original';
    if (value <= 5) return 'Very good quality';
    if (value <= 10) return 'Visible compression';
    return 'Low quality.';
  }
  // H.265 looks as good as H.264 at a CRF about 5 higher, and is not lossless at 0.
  const shift = info.id === 'hevc' ? 5 : 0;
  if (value === 0) return shift ? 'Highest quality' : 'Lossless after YUV 4:2:0 conversion, which can reduce color detail';
  if (value <= 18 + shift) return 'Nearly indistinguishable from the original';
  if (value <= 23 + shift) return 'Very good quality';
  if (value <= 30 + shift) return 'Visible compression';
  return 'Low quality.';
});
const gopSize = ref<number | string>('');
// The picture's size, without a packed alpha mask: the source's unless changed, which scales it.
const width = ref<number | string>('');
const height = ref<number | string>('');
const keepAspect = ref(true);
const validDimension = (value: number | string) => typeof value === 'number' && Number.isInteger(value) && value >= 1
  && value <= (options.value?.maxSize ?? 0);
const validSize = computed(() => validDimension(width.value) && validDimension(height.value));
const scaling = computed(() => !!options.value && validSize.value
  && (width.value !== options.value.width || height.value !== options.value.height));
const sizeNote = computed(() => {
  const current = options.value;
  if (!current || !validSize.value) return '';
  if (!scaling.value) return 'The source size';
  const odd = Number(width.value) % 2 || Number(height.value) % 2 ? ' · an odd size gets a transparent column or row' : '';
  return `Scaled from ${current.width} × ${current.height}${odd}`;
});

// With the aspect ratio kept, the other side follows, rounded to an even number as H.264 needs, or the source's own.
function resize(side: 'width' | 'height', event: Event) {
  const text = (event.target as HTMLInputElement).value;
  const value = text === '' ? '' : Number(text);
  const current = options.value;
  (side === 'width' ? width : height).value = value;
  if (!current || !keepAspect.value || !validDimension(value)) return;
  const [from, to] = side === 'width' ? [current.width, current.height] : [current.height, current.width];
  const other = value === from ? to : Math.max(2, Math.round(Number(value) * to / from / 2) * 2);
  (side === 'width' ? height : width).value = Math.min(other, current.maxSize);
}

function useSourceSize(result: { width: number; height: number }) {
  width.value = result.width;
  height.value = result.height;
}

// The rotated mask turned a quarter keeps its aspect ratio at the picture's height, rounded to an even width.
const defaultMaskWidth = computed(() => {
  if (!validSize.value) return null;
  const [columns, rows] = [Number(width.value), Number(height.value)].map(value => value + value % 2);
  return Math.min(options.value?.maxSize ?? 8192, Math.max(2, Math.round(rows * rows / columns / 2) * 2));
});
watch(defaultMaskWidth, (value, previous) => {
  if (value !== null && (maskWidth.value === previous || maskWidth.value === '')) maskWidth.value = value;
});
const validMaskWidth = computed(() => layout.value !== 'halpha-rotated' || (typeof maskWidth.value === 'number'
  && Number.isInteger(maskWidth.value) && maskWidth.value >= 2 && maskWidth.value % 2 === 0 && maskWidth.value <= (options.value?.maxSize ?? 0)));

function useFormat(value: MovieFormat) {
  layout.value = layoutOf(value);
  const mask = rotatedMaskWidth(value);
  if (mask !== null) maskWidth.value = mask;
}

// The options' rotated format gives the mask's width before one is chosen.
function useMaskWidth(formats: MovieFormat[]) {
  const mask = formats.map(rotatedMaskWidth).find(value => value !== null);
  if (mask != null) maskWidth.value = mask;
}

// A new encoder brings its default quality and, unless it was changed, its keyframe interval; the path takes its
// default file type unless the encoder writes the path's.
function chooseEncoder(value: MovieEncoder) {
  const previous = encoderInfo.value;
  encoder.value = value;
  const info = encoderInfo.value;
  if (!info) return;
  quality.value = info.defaultQuality;
  if (!previous || gopSize.value === '' || gopSize.value === previous.gopSize) gopSize.value = info.gopSize;
  if (!info.extensions.includes(extensionOf(path.value))) path.value = path.value.replace(/(\.[^./]+)?$/, info.extensions[0]);
}
const descriptor = ref('');
// Replace a file already at the path instead of refusing it; the replaced file is saved in the backups.
const overwrite = ref(false);
// Declare the movie under a new RSS key in the descriptor, or only make its file.
const declare = ref(true);
const name = computed(() => props.row.sequence?.id ?? splitPath(props.row.resource).name);
const outputPath = computed(() => path.value.trim().replaceAll('\\', '/'));
// A movie remade at another path makes a new file there; the movie stays, and its RSS keys move unless that is unticked.
const newFile = computed(() => !!recreation.value && outputPath.value !== recreation.value.path);
const moveKeys = ref(true);
// The format the RSS keys declare: the game engine's name for a rotated mask that it reads the same way.
const declaredFormat = computed<MovieFormat>(() => {
  const columns = Number(width.value);
  return nativeMovieFormat(format.value, columns + columns % 2);
});
const formatChanging = computed(() => !!recreation.value && declaredFormat.value !== recreation.value.currentFormat);
// The path's file type, when the encoder writes it.
const extension = computed(() => {
  const value = extensionOf(outputPath.value);
  return encoderInfo.value?.extensions.includes(value) ? value : undefined;
});
const validFps = computed(() => Number.isFinite(fps.value) && Number(fps.value) > 0);
// Omit the override when the displayed default is used so FFmpeg gets the exact sequence rate.
const fpsOverride = computed(() => !recreating && fps.value === options.value?.fps ? undefined : Number(fps.value));
// The rate FFmpeg is given, as a fraction: MPEG-2 stores only some, and is given the nearest, each frame kept.
const encodedRate = computed<[number, number] | null>(() => {
  const current = options.value;
  if (!current || !validFps.value) return null;
  const override = fpsOverride.value;
  const rate: [number, number] = override === undefined ? [1000, current.frameTime] : [override, 1];
  return encoder.value === 'mpeg2' ? mpeg2Rate(rate[0] / rate[1]) : rate;
});
const mpeg2Note = computed(() => {
  const rate = encodedRate.value;
  if (encoder.value !== 'mpeg2' || !rate || !options.value) return '';
  const requested = fpsOverride.value ?? 1000 / options.value.frameTime;
  const stored = rate[0] / rate[1];
  return Math.abs(stored - requested) < 5e-4 ? '' : `MPEG-2 stores ${Number(stored.toFixed(3))} fps, the nearest rate it can, with every frame`;
});
const outputTiming = computed(() => {
  const rate = encodedRate.value;
  if (!rate || !options.value) return null;
  const frameTime = 1000 * rate[1] / rate[0];
  const duration = options.value.frames * (frameTime / 1000);
  if (!Number.isFinite(duration) || !Number.isFinite(frameTime) || frameTime <= 0) return null;
  return { frameTime: Number(frameTime.toFixed(3)), duration: Number(duration.toFixed(3)) };
});
const gopArgument = computed(() => {
  const value = gopSize.value;
  if (options.value && typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= options.value.maxGopSize) {
    return value;
  }
});
const keyframeInterval = computed(() => {
  const current = options.value;
  const frames = gopArgument.value;
  if (!current || frames === undefined) return '';
  if (frames <= 1) return 'I-frame every frame';
  if (frames === current.maxGopSize) return 'No maximum I-frame interval';
  const fraction = encodedRate.value;
  if (!fraction) return '';
  const seconds = Number((frames * fraction[1] / fraction[0]).toPrecision(4));
  return Number.isFinite(seconds) ? `I-frame every ${seconds} second${plural(seconds)} or sooner` : '';
});

async function loadRecreation(chosen?: string) {
  reading.value = true;
  loadError.value = '';
  try {
    const first = !recreation.value;
    const result = await recreateMovieOptions(props.row.id, chosen);
    // A size left at the previous source's follows the new source.
    if (first || !scaling.value) useSourceSize(result);
    recreation.value = result;
    source.value = result.source;
    if (first) path.value = result.path;
    if (first || !result.formats.map(layoutOf).includes(layout.value)) useFormat(result.movieFormat);
    // The movie's own rotated mask gives its width, also when its frames are chosen after a sequence.
    if (first || rotatedMaskWidth(result.frameFormat ?? undefined) !== null) useMaskWidth(result.formats);
    if (first) {
      fps.value = result.fps > 0 ? result.fps : '';
      chooseEncoder(result.encoder);
    }
  } catch (e) {
    loadError.value = (e as Error).message;
    // The options still shown are the previous source's.
    if (recreation.value) source.value = recreation.value.source;
  } finally { reading.value = false; }
}

onMounted(async () => {
  if (recreating) return loadRecreation();
  try {
    const result = await movieOptions(props.row.id);
    creation.value = result;
    key.value = result.id;
    path.value = result.path;
    useFormat(result.movieFormat);
    useMaskWidth(result.formats);
    fps.value = result.fps > 0 ? result.fps : '';
    chooseEncoder(result.encoder);
    useSourceSize(result);
    descriptor.value = result.descriptors[0] ?? '';
  } catch (e) {
    loadError.value = (e as Error).message;
  }
});

// Switching the format keeps the path's -rgba suffix in step with it.
function chooseLayout(value: Layout) {
  if (!recreating) {
    if (value !== 'opaque' && !/-rgba\.[^./]+$/i.test(path.value)) path.value = path.value.replace(/(\.[^./]+)$/, '-rgba$1');
    if (value === 'opaque') path.value = path.value.replace(/-rgba(\.[^./]+)$/i, '$1');
  }
  layout.value = value;
}
const layouts = computed(() => [...new Set(options.value?.formats.map(layoutOf) ?? [])]);

const problems = computed(() => {
  const result: string[] = [];
  if (!options.value) return result;
  if (creation.value && declare.value) {
    const id = key.value.trim();
    if (!id) result.push('The movie needs an RSS key.');
    else if (!/^[A-Za-z0-9_.-]+$/.test(id)) result.push('An RSS key is letters, digits, underscores, dots and hyphens.');
    else {
      // Entries of one key that differ by resolution or language are different resources.
      const taken = creation.value.variants.length ? creation.value.variants : [{}];
      const clash = taken.find(variant => creation.value!.keys.some(([other, resolution, language]) =>
        other === id && resolution === (variant.resolution ?? null) && language === (variant.language ?? null)));
      if (clash) {
        const detail = [clash.language, clash.resolution].filter(Boolean).join(' ');
        result.push(`${id} is the key of another resource of the game${detail ? ` for ${detail}` : ''}.`);
      }
    }
  }
  if (!extension.value) result.push(`The path is a ${listed(encoderInfo.value?.extensions ?? [])} file in the game folder.`);
  if (!validFps.value) result.push('Enter a frame rate greater than zero.');
  if (!validSize.value) result.push(`Enter a whole width and height from 1 to ${number(options.value.maxSize)} pixels.`);
  if (gopArgument.value === undefined) result.push(`Enter a whole keyframe interval from 0 to ${number(options.value.maxGopSize)} frames.`);
  if (!validMaskWidth.value) result.push(`Enter an even mask width from 2 to ${number(options.value.maxSize)} pixels.`);
  if (creation.value && declare.value && !descriptor.value) result.push('The game has no RssMoviesData.json to declare the movie in.');
  return result;
});
// One Movie entry for each ImageSequence entry of the sequence's id with its frames, with its resolution and language.
const entries = computed(() => {
  const movieFormat = layout.value === 'opaque' ? {} : {movieFormat: declaredFormat.value};
  return (creation.value?.variants ?? [{}]).map(variant => ({id: key.value.trim(), path: outputPath.value, ...movieFormat, ...variant}));
});
const variantsLabel = computed(() => (creation.value?.variants.length ?? 0) > 1
  ? `${creation.value!.variants.map(variant => [variant.language, variant.resolution].filter(Boolean).join(' ')).join(', ')}` : '');
const entry = computed(() => JSON.stringify(entries.value.length > 1 ? entries.value : entries.value[0] ?? {}, null, 4));

// The field being edited, whose arguments the command highlights: its data-field.
type Field = 'path' | 'size' | 'rate' | 'encoder' | 'gop' | 'quality';
const focused = ref<Field | ''>('');
function onFocus(event: FocusEvent) {
  focused.value = ((event.target as HTMLElement).closest<HTMLElement>('[data-field]')?.dataset.field ?? '') as Field | '';
}

// The field that sets a template argument, from the argument and its group: the encoder's codec and options, the
// output's muxer and file, and each value with its option.
function fieldOf(group: string[], index: number): Field | undefined {
  const argument = group[index];
  if (group.includes('-c:v')) return argument === '-an' ? undefined : 'encoder';
  if (argument === '{output}' || (group.includes('-f') && !group.includes('rawvideo'))) return 'path';
  const values: Record<string, Field> = {'{size}': 'size', '{rate}': 'rate', '{quality}': 'quality', '{gopSize}': 'gop'};
  return values[argument] ?? values[group[index + 1]];
}

// FFmpeg's input size: the scaled picture, padded to even sides, and its packed alpha mask beside it.
const encodedSize = computed(() => {
  const current = options.value;
  if (!current) return '';
  const known = current.ffmpeg.sizes[format.value];
  if (!scaling.value && known) return known;
  const [columns, rows] = [Number(width.value), Number(height.value)].map(value => value + value % 2);
  if (layout.value === 'halpha-rotated') return `${columns + Number(maskWidth.value)}x${rows}`;
  if (layout.value.startsWith('valpha')) return `${columns}x${rows * 2}`;
  if (layout.value.startsWith('halpha')) return `${columns * 2}x${rows}`;
  return `${columns}x${rows}`;
});
const sizeArguments = computed(() => scaling.value ? {width: Number(width.value), height: Number(height.value)} : {});

// The command as text segments, each with the field that sets it: consecutive arguments of one field are one segment.
const commandSegments = computed(() => {
  const current = options.value;
  if (!current) return [];
  const output = outputPath.value;
  const quotedOutput = /^[\w./-]+$/.test(output) ? output : "'" + output.replaceAll("'", "'\\''") + "'";
  const rate = encodedRate.value;
  const replacements: Record<string, string> = {
    '{size}': encodedSize.value,
    '{rate}': rate ? (rate[1] === 1 ? String(rate[0]) : `${rate[0]}/${rate[1]}`) : '{rate}',
    '{quality}': String(quality.value ?? '{quality}'),
    '{gopSize}': String(gopArgument.value ?? '{gopSize}'),
    '{output}': output ? quotedOutput : '{output}',
  };
  const templates = current.ffmpeg.arguments[encoder.value] ?? {};
  const template = templates[extension.value ?? ''] ?? Object.values(templates)[0] ?? [];
  const segments: { text: string; field?: Field }[] = [{text: 'ffmpeg '}];
  const add = (text: string, field?: Field) => {
    const last = segments.at(-1)!;
    if (last.field === field) last.text += text;
    else segments.push({text, field});
  };
  template.forEach((group, line) => {
    if (line) add(' \\\n  ');
    group.forEach((argument, index) => {
      const field = fieldOf(group, index);
      // The space between two arguments of one field is part of their segment.
      if (index) add(' ', field && fieldOf(group, index - 1) === field ? field : undefined);
      add(replacements[argument] ?? argument, field);
    });
  });
  return segments;
});
const ffmpegCommand = computed(() => commandSegments.value.map(segment => segment.text).join(''));

async function create() {
  if (!options.value || quality.value === null || gopArgument.value === undefined || problems.value.length || busy.value || reading.value) return;
  const encoding = {encoder: encoder.value, quality: quality.value, gopSize: gopArgument.value};
  if (recreation.value) {
    const body = {
      asset: props.row.id, source: recreation.value.source, movieFormat: format.value, fps: Number(fps.value), ...encoding,
      ...sizeArguments.value, ...(newFile.value ? {path: outputPath.value, moveKeys: moveKeys.value} : {})
    };
    if (await recreateMovie(body, recreation.value.path)) emit('close');
    return;
  }
  const body = {
    asset: props.row.id, id: key.value.trim(), path: outputPath.value, descriptor: descriptor.value,
    movieFormat: format.value, fps: fpsOverride.value, ...encoding, overwrite: overwrite.value,
    declare: declare.value, ...sizeArguments.value
  };
  if (await createMovie(body, {id: options.value.sequenceId, loopCount: options.value.loopCount})) emit('close');
}
</script>

<template>
  <AppModal :title="recreating ? `Recreate ${name}` : `Make a movie of ${name}`" stacked dialog-class="movie-dialog modal-dialog-scrollable"
            @close="busy !== 'movie' && emit('close')">
    <form class="modal-body movie-body" @submit.prevent="create" @focusin="onFocus">
      <p v-if="loadError" class="text-danger" :class="{'mb-0': !options}" role="alert">{{ loadError }}</p>
      <p v-if="!options && !loadError" class="text-muted mb-0"><i aria-hidden="true" class="mdi mdi-loading mdi-spin"/> Reading
        the frames…</p>
      <template v-if="options">
        <dl v-if="recreation" class="movie-facts" aria-label="Current movie parameters">
          <div>
            <dt class="text-muted">current size</dt>
            <dd>{{ recreation.current.width }} × {{ recreation.current.height }}</dd>
          </div>
          <div>
            <dt class="text-muted">frames</dt>
            <dd>{{ number(recreation.current.frames) }}</dd>
          </div>
          <div>
            <dt class="text-muted">FPS</dt>
            <dd>{{ recreation.current.fps }}</dd>
          </div>
          <div>
            <dt class="text-muted">language</dt>
            <dd>{{ recreation.languages.map(value => value ?? 'null').join(', ') || 'null' }}</dd>
          </div>
          <div>
            <dt class="text-muted">resolution</dt>
            <dd>{{ recreation.resolutions.map(value => value ?? 'null').join(', ') || 'null' }}</dd>
          </div>
        </dl>
        <dl v-else class="movie-facts" aria-label="Source sequence parameters">
          <div>
            <dt class="text-muted">frameTime</dt>
            <dd>{{ options.frameTime }}</dd>
          </div>
          <div>
            <dt class="text-muted">loopCount</dt>
            <dd>{{ options.loopCount }}</dd>
          </div>
          <div>
            <dt class="text-muted">loopTo</dt>
            <dd>{{ options.loopTo ?? 'null' }}</dd>
          </div>
          <div>
            <dt class="text-muted">language</dt>
            <dd>{{ creation?.language ?? 'null' }}</dd>
          </div>
          <div>
            <dt class="text-muted">resolution</dt>
            <dd>{{ sourceResolutions }}</dd>
          </div>
        </dl>
        <div v-if="recreation" class="movie-field">
          <label class="movie-label" for="movie-source">Source</label>
          <select id="movie-source" v-model="source" class="form-control form-control-sm" :disabled="reading || !!busy"
                  :aria-describedby="recreation.source === row.id ? 'movie-source-note' : undefined"
                  @change="loadRecreation(source)">
            <option v-for="item in recreation.sources" :key="item.asset" :value="item.asset" :title="item.resource">
              {{ item.name }} ({{ number(item.frames) }} frame{{ plural(item.frames) }})
            </option>
            <option :value="row.id">This movie's own frames</option>
          </select>
          <small v-if="recreation.source === row.id" id="movie-source-note" class="movie-field-note text-muted">Encoding
            a movie again loses some quality. Choose its image sequence when it has one.</small>
        </div>
        <div v-if="!recreating" class="movie-field">
          <label class="movie-label" for="movie-key">RSS key</label>
          <input id="movie-key" v-model="key" class="form-control form-control-sm movie-code" :required="declare"
                 :disabled="!declare" maxlength="200" spellcheck="false" autocomplete="off">
          <label class="movie-check">
            <input id="movie-declare" v-model="declare" type="checkbox"> Add a new RSS key
          </label>
        </div>
        <div class="movie-field" data-field="path">
          <label class="movie-label" for="movie-path">Path</label>
          <div class="movie-path">
            <input id="movie-path" v-model="path" class="form-control form-control-sm movie-code" required
                   maxlength="1000" spellcheck="false" autocomplete="off"
                   :aria-describedby="(variantsLabel && declare ? 'movie-path-variants' : undefined) ?? (newFile ? 'movie-new-file' : undefined)">
            <button v-if="recreation" type="button" class="details-icon" :disabled="!newFile" aria-label="Use the movie's path"
                    title="Use the movie's path" @click="path = recreation.path">
              <i aria-hidden="true" class="mdi mdi-restore"/>
            </button>
          </div>
          <small v-if="variantsLabel && declare" id="movie-path-variants" class="movie-field-note movie-variants text-muted">Declared
            for {{ variantsLabel }}</small>
          <small v-if="recreation && newFile" id="movie-new-file" class="movie-field-note movie-variants text-muted">A new
            file: {{ recreation.path }} stays</small>
          <label v-if="recreation && newFile && recreation.declared" class="movie-check">
            <input id="movie-move-keys" v-model="moveKeys" type="checkbox"> Move its RSS keys to the new file
          </label>
          <label v-if="!recreating" class="movie-check">
            <input id="movie-overwrite" v-model="overwrite" type="checkbox"> Overwrite the existing file
          </label>
        </div>
        <div class="movie-field" data-field="size">
          <label class="movie-label" for="movie-width">Size</label>
          <div class="movie-size">
            <input id="movie-width" :value="width" type="number" min="1" :max="options.maxSize" step="1"
                   class="form-control form-control-sm" required aria-label="Width in pixels"
                   :aria-describedby="sizeNote ? 'movie-size-note' : undefined"
                   @input="resize('width', $event)">
            <span aria-hidden="true">×</span>
            <input id="movie-height" :value="height" type="number" min="1" :max="options.maxSize" step="1"
                   class="form-control form-control-sm" required aria-label="Height in pixels"
                   :aria-describedby="sizeNote ? 'movie-size-note' : undefined"
                   @input="resize('height', $event)">
            <button type="button" class="details-icon" :disabled="!scaling" aria-label="Use the source size"
                    title="Use the source size" @click="useSourceSize(options)">
              <i aria-hidden="true" class="mdi mdi-restore"/>
            </button>
          </div>
          <small v-if="sizeNote" id="movie-size-note" class="movie-field-note text-muted">{{ sizeNote }}</small>
          <label class="movie-check">
            <input id="movie-keep-aspect" v-model="keepAspect" type="checkbox"> Keep the aspect ratio
          </label>
        </div>
        <div class="movie-field" data-field="rate">
          <label class="movie-label" for="movie-fps">Frames per second</label>
          <input id="movie-fps" v-model="fps" type="number" step="any" class="form-control form-control-sm" required
                 :aria-describedby="[outputTiming && 'movie-output-frame-time', mpeg2Note && 'movie-mpeg2-rate'].filter(Boolean).join(' ') || undefined">
          <small v-if="outputTiming" id="movie-output-frame-time" class="movie-field-note text-muted">Output frame time
            {{ outputTiming.frameTime }} ms · output duration {{ outputTiming.duration }} s</small>
          <small v-if="mpeg2Note" id="movie-mpeg2-rate" class="movie-field-note text-muted">{{ mpeg2Note }}</small>
        </div>
        <div class="movie-field" data-field="encoder">
          <label class="movie-label" for="movie-encoder">Encoder</label>
          <select id="movie-encoder" class="form-control form-control-sm" :value="encoder" :disabled="options.encoders.length === 1"
                  @change="chooseEncoder(($event.target as HTMLSelectElement).value as MovieEncoder)">
            <option v-for="item in options.encoders" :key="item.id" :value="item.id">{{ item.name }} ({{ item.extensions.join(', ') }})</option>
          </select>
        </div>
        <div class="movie-field" data-field="gop">
          <label class="movie-label" for="movie-gop-size">Keyframe interval</label>
          <input id="movie-gop-size" v-model="gopSize" type="number" min="0" :max="options.maxGopSize" step="1"
                 class="form-control form-control-sm" required
                 :aria-describedby="keyframeInterval ? 'movie-gop-hint' : undefined">
          <small v-if="keyframeInterval" id="movie-gop-hint" class="movie-field-note text-muted">{{
              keyframeInterval
            }}</small>
        </div>
        <div class="movie-field" data-field="quality">
          <label class="movie-label" for="movie-quality">{{ encoderInfo?.quality === 'q:v' ? 'Quality (q:v)' : 'CRF' }}</label>
          <select id="movie-quality" v-model="quality" class="form-control form-control-sm"
                  aria-describedby="movie-quality-note">
            <option v-for="value in qualityValues" :key="value" :value="value">{{
                value
              }}{{ value === encoderInfo?.defaultQuality ? ' (default)' : '' }}
            </option>
          </select>
          <small id="movie-quality-note" class="movie-field-note text-muted" aria-live="polite">{{ qualityNote }}</small>
        </div>
        <div class="movie-field" data-field="size">
          <label class="movie-label" for="movie-format">Format</label>
          <select id="movie-format" class="form-control form-control-sm" :value="layout" :disabled="layouts.length === 1"
                  :aria-describedby="[needsNativeSupport && 'movie-alpha-note', foundAlpha && 'movie-found-alpha'].filter(Boolean).join(' ') || undefined"
                  @change="chooseLayout(($event.target as HTMLSelectElement).value as Layout)">
            <option v-for="item in layouts" :key="item" :value="item">{{ LAYOUTS[item] }}</option>
          </select>
          <small v-if="needsNativeSupport" id="movie-alpha-note" class="movie-field-note text-muted">Plays with alpha in
            GDA Sync. Native playback requires renderer support for this layout.</small>
          <small v-if="foundAlpha" id="movie-found-alpha" class="movie-field-note text-muted">The movie's frames are
            packed as {{ foundAlpha }}, which {{ recreation?.declared ? 'its RSS keys do not declare' : 'no RSS key declares' }}.</small>
        </div>
        <div v-if="layout === 'halpha-rotated'" class="movie-field" data-field="size">
          <label class="movie-label" for="movie-mask-width">Mask width</label>
          <input id="movie-mask-width" v-model="maskWidth" type="number" min="2" :max="options.maxSize" step="2"
                 class="form-control form-control-sm" required aria-describedby="movie-mask-note">
          <small id="movie-mask-note" class="movie-field-note text-muted">The mask turned a quarter clockwise, as wide as this and
            as high as the picture</small>
        </div>
        <div v-if="creation && declare && creation.descriptors.length > 1" class="movie-field">
          <label class="movie-label" for="movie-descriptor">Descriptor</label>
          <select id="movie-descriptor" v-model="descriptor" class="form-control form-control-sm">
            <option v-for="item in creation.descriptors" :key="item" :value="item">{{ item }}</option>
          </select>
        </div>
        <section v-if="!recreating && declare" aria-labelledby="movie-entry-heading">
          <div class="movie-preview-heading">
            <h6 id="movie-entry-heading" class="movie-heading">{{ descriptor || 'RssMoviesData.json' }} · movies<template
                v-if="entries.length > 1"> · {{ entries.length }} entries</template></h6>
            <button type="button" class="details-icon" aria-label="Copy movie entry JSON" title="Copy movie entry JSON"
                    @click="copy(entry, 'Movie entry copied to clipboard.')">
              <i aria-hidden="true" class="mdi mdi-content-copy"/>
            </button>
          </div>
          <pre class="movie-preview">{{ entry }}</pre>
        </section>
        <section aria-labelledby="movie-ffmpeg-heading">
          <div class="movie-preview-heading">
            <h6 id="movie-ffmpeg-heading" class="movie-heading">FFmpeg Command</h6>
            <button type="button" class="details-icon" aria-label="Copy FFmpeg command" title="Copy FFmpeg command"
                    @click="copy(ffmpegCommand, 'FFmpeg command copied to clipboard.')">
              <i aria-hidden="true" class="mdi mdi-content-copy"/>
            </button>
          </div>
          <pre class="movie-preview movie-command-preview" tabindex="0"
               aria-labelledby="movie-ffmpeg-heading"><span v-for="(segment, index) in commandSegments" :key="index" :class="{'movie-command-focus': segment.field && segment.field === focused}">{{ segment.text }}</span></pre>
        </section>
        <ul v-if="problems.length" class="movie-problems text-danger">
          <li v-for="problem in problems" :key="problem">{{ problem }}</li>
        </ul>
      </template>
      <button type="submit" hidden/>
    </form>
    <div class="modal-footer movie-footer">
      <span v-if="recreation && newFile" class="text-muted">The movie stays. {{ recreation.declared && moveKeys
          ? `Its RSS keys name the new file${formatChanging ? ` and declare ${declaredFormat}` : ''}, their descriptors' previous versions saved in your backups.`
          : 'No RSS key names the new file.' }} Undoing removes the new file.</span>
      <span v-else-if="removingAlpha" class="text-muted">The movie and its declarations will be updated to remove alpha. Previous versions are saved in your backups.</span>
      <span v-else-if="formatChanging" class="text-muted">The movie and its declarations will be updated to {{ declaredFormat }}. Previous versions are saved in your backups.</span>
      <span v-else-if="recreating" class="text-muted">The recreated movie keeps its path and RSS keys. Its previous version is saved in your backups.</span>
      <span v-else-if="!declare" class="text-muted">The sequence stays and no RSS key is added. {{ overwrite
          ? 'A file already at the path is replaced and saved in your backups, and the entries naming it get its format.' : 'Undoing removes the movie.' }}</span>
      <span v-else-if="overwrite" class="text-muted">The sequence stays. A file already at the path is replaced, and the entries naming it get its format. The previous versions are saved in your backups.</span>
      <span v-else class="text-muted">The sequence stays. The descriptor's previous version is saved in your backups, and undoing removes the movie.</span>
      <button type="button" class="btn btn-primary btn-sm" :disabled="!options || !!problems.length || !!busy || reading"
              @click="create">
        <i v-if="busy === 'movie'" aria-hidden="true"
           class="mdi mdi-loading mdi-spin"/>{{ busy === 'movie' ? 'Encoding…' : 'Make movie' }}
      </button>
    </div>
  </AppModal>
</template>

<style scoped>
.movie-body {
  padding: 14px 16px;
}

.movie-facts {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 4px 16px;
  margin: 0 0 12px;
  padding: 0;
  font-size: 0.8125rem;
}

.movie-facts > div {
  display: flex;
  gap: 6px;
}

.movie-facts dt {
  font-weight: 400;
}

.movie-facts dd {
  margin: 0;
}

.movie-field {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  align-items: center;
  gap: 4px 6px;
  margin-bottom: 6px;
}

.movie-label {
  margin: 0;
  color: #4a4a4a;
  font-size: 0.8125rem;
}

.movie-field:has(> .movie-field-note) > .movie-label {
  grid-area: 1 / 1 / span 2;
  align-self: start;
  margin-top: 4px;
}

.movie-field-note {
  grid-column: 2;
  text-transform: lowercase;
}

.movie-variants {
  text-transform: none;
}

.movie-check {
  grid-column: 2;
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 0;
  font-size: 0.8125rem;
  color: #4a4a4a;
}

.movie-size {
  display: flex;
  align-items: center;
  gap: 6px;
}

.movie-size > input {
  width: 96px;
}

.movie-path {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

/* The command's arguments that the field being edited sets. */
.movie-command-focus {
  border-radius: 3px;
  background: #e1e0fa;
  box-shadow: 0 0 0 1px #4b49ac;
}

.movie-code {
  font-family: monospace;
}

.movie-heading {
  margin: 0;
  font-size: 0.75rem;
  color: #6c757d;
}

.movie-preview {
  margin: 0;
  padding: 8px 10px;
  border-radius: 6px;
  background: #f6f8fa;
  font-size: 12px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.movie-preview-heading {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 10px;
}

.movie-command-preview {
  white-space: pre;
  overflow-x: auto;
}

.movie-problems {
  margin: 8px 0 0;
  padding-left: 18px;
  font-size: 0.8125rem;
}

.movie-footer {
  gap: 8px;
}

.movie-footer > span {
  flex: 1;
  font-size: 0.75rem;
}
</style>
