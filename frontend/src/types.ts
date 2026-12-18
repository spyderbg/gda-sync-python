export type AssetType = 'texture' | 'model' | 'material' | 'audio' | 'font' | 'rtf' | 'view' | 'movie' | 'other';
/** The Asset library's sections: textures are listed as images and image sequences, any other asset by its type. */
export type AssetSection = 'image' | 'sequence' | Exclude<AssetType, 'texture'>;
export type AssetStatus = 'new' | 'modified' | 'synced';
export type FolderKey = 'source' | 'destination';
export type View ='dashboard' | 'library' | 'pending' | 'rssSync' | 'history' | 'backups' | 'settings' | 'globalSettings' | 'game' | 'gameTools' | 'viewLayout' | 'imageStudio';

/** A file of the game folder, which the asset library lists. */
export interface Asset {
  id: string; name: string; path: string; folder: string; extension: string;
  type: AssetType; size: number; modifiedAt: string;
  dimensions?: { width: number; height: number; format: string; mipmaps?: number };
  preview: boolean; previewError?: string;
}
/** A file of the GDA folder with its status against the game file at the same relative path, as the dashboard counts it. */
export interface ComparedAsset extends Asset { status: AssetStatus }
/** `source` is the GDA folder files are copied from, `destination` the game folder they are copied to. */
export interface WorkspaceEntry { id: string; name: string; source: string; destination: string; demo?: boolean }
/** The selected workspace's settings. source and destination are its folders expanded; templates holds them as
 * workspace.json writes them, with global paths such as {games_root_path}. */
export interface WorkspaceConfig {
  name: string; source: string; destination: string; demo: boolean; port?: number; defaultWorkspace?: string; workspaces?: WorkspaceEntry[];
  templates?: { source: string; destination: string };
}
export interface Activity {
  /** cleanup removes the declarations of invalid resources, or deletes supplementary ones; report generates an asset
   * report; edit moves the elements of a view; restore copies files back from the backups. */
  id: string; date: string; action: 'sync' | 'scan' | 'settings' | 'cleanup' | 'report' | 'edit' | 'restore';
  message: string; files: string[]; bytes?: number;
}
/** An operation's backups: the files it replaced or deleted, at their paths relative to root, the folder it changed. A
 * backup from before these records (legacy) has no action or message; when its workspace is not known, it has no root
 * and cannot be restored. */
export interface BackupOperation {
  id: string; date: string; action: 'sync' | 'cleanup' | 'edit' | 'restore' | 'backup' | 'move' | 'rename'; message: string; legacy: boolean;
  workspace: { id: string; name: string } | null; root: string | null; fileCount: number; size: number; restorable: boolean;
}
/** A file of an operation's backups: what the operation did to it, and how it is now: the same as its backup, changed
 * since, or missing (deleted, or not restored yet). */
export interface BackupFile { path: string; change: 'replaced' | 'deleted' | 'created'; size: number; now: 'same' | 'changed' | 'missing' | 'unknown'; currentPath?: string }
/** A descriptor entry that an operation removed, which restoring it puts back: the descriptor's path relative to the
 * operation's root, the list it was in, and the entry with its fields. */
export interface BackupDeclaration { path: string; list: string; entry: Record<string, unknown> }
export interface BackupList { backups: BackupOperation[]; backupPath: string; workspaceId: string }
export interface RestoreResult { restored: string[]; skipped: string[]; failures: { name: string; message: string }[]; library: LibraryResponse }

/** The app's own settings, which all workspaces share (GET /api/app-settings). workingPath is config.working_path of
 * workspace.json as written ("" when it names none), and workingFolder what it expands to. The app keeps its data in
 * dataFolder, and from its next start in nextFolder: the working folder, or defaultFolder when there is none, unless
 * EGT_GDA_SYNC_HOME (environmentFolder) chooses the folder. globalPaths are those the working path can use. */
export interface AppSettings {
  workingPath: string; workingFolder: string; dataFolder: string; defaultFolder: string; nextFolder: string;
  environmentFolder: string; restartNeeded: boolean; configPath: string; globalPaths: Record<string, string>;
}

export interface LibraryResponse {
  config: WorkspaceConfig; activity: Activity[]; scannedAt: string; backupPath: string; rssSync: RssSyncStatus;
  /** The global paths of workspace.json, expanded, by name: what {name} stands for in a *_path field. */
  globalPaths?: Record<string, string>;
  /** The newest asset report of the active workspace, which the asset library shows. */
  assetReport: AssetReportStatus;
  /** The active workspace's folders that do not exist on disk. */
  missingFolders: FolderKey[];
}

/** The asset report: the game's assets, without a comparison with the GDA. A declared file is "available" when it
 * exists, "missing" when it does not and "invalid" when its path leads outside the resources folder; a file of the game
 * that nothing declares is "supplementary". An image sequence takes the status of its frames, like in the GDA sync. */
export type AssetCategory = 'available' | 'missing' | 'invalid' | 'supplementary';
/** A descriptor entry that loads a file: where it is, the entry's type (Image, ImageSequence, AudioEvent…) and id, and a
 * Font entry's declared characters and size in pixels. In the asset report, a Font entry of a font file also has how
 * many of its characters the font has. GDA sync reports from earlier versions have only the descriptor and line. */
export interface AssetDeclaration {
  descriptor: string; line: number; type?: string; id?: string; chars?: string; size?: number; coverage?: FontCoverage;
  language?: string; resolution?: string;
  /** How a Movie entry's movie is encoded, such as valpha, whose frames stack the picture over its alpha. */
  movieFormat?: string;
}
/** Of the characters a Font entry declares, without the ones that are never drawn: how many the font has, and the
 * code points of the first ones it misses. */
export interface FontCoverage { declared: number; covered: number; missing: number[]; missingCount: number }
/** A sample text of a writing system that a font can draw, with the two characters a card shows large. */
export interface FontSample { script: string; pair: string; text: string }
/** A TrueType or OpenType font's format, names, version, glyph count and the samples it can draw. Reports from before
 * version 2 have no samples. */
export interface FontFacts {
  format: string; family?: string; style?: string; fullName?: string; version?: string; glyphs?: number; samples?: FontSample[];
}
/** A page of an RTF: its name, resolution and the absolute path of its background image, which is null when the
 * project does not map it, and how many text sections it has. */
export interface RtfPage { id: string; width: number; height: number; standard?: string; background: string | null; found: boolean; sections: number }
/** An image or video that an RTF's pages draw but that does not exist; path, relative to the project's folder,
 * is null when the project does not map the id. */
export interface RtfMissingFile { kind: 'image' | 'video'; id: string; path: string | null }
/** An RTF, a project of the RTF Tool such as a game's help screens: its tool version, languages and pages, how many
 * images and videos its pages draw, its texts and styles, and the first of the images and videos it misses. Reports
 * from before version 3 have none. */
export interface RtfFacts {
  version?: string; languages: string[]; pages: RtfPage[]; images: number; videos: number; texts: number; styles: number;
  missing: RtfMissingFile[]; missingCount: number;
}
/** What the report knows of a file that exists; a font file also has its font facts, and an RTF its pages, or
 * why they cannot be read. */
export interface FileFacts {
  size?: number; modifiedAt?: string; dimensions?: { width: number; height: number; format: string; mipmaps?: number };
  preview?: boolean; previewError?: string; font?: FontFacts; fontError?: string; rtf?: RtfFacts; rtfError?: string;
  view?: ViewFacts; viewError?: string; movie?: MovieFacts; movieError?: string;
}
/** What OpenCV reads of a movie: its frame size, frame rate, frames, duration in seconds and codec. */
export interface MovieFacts { width: number; height: number; fps: number; frames: number; duration: number; codec?: string }
export interface AssetFrame extends FileFacts { category: AssetCategory; status: string; resource: string; resourcePath: string; source?: RssRectangle }
export interface AssetSequence {
  id: string | null; guessed?: boolean; frameTime: number; loopCount: number; loopTo: number | null; paths: string[]; frames: AssetFrame[];
}
/** A file in an RTF's folder, by its path in the folder, with its type and, for an image, its size in pixels. */
export interface RtfFolderFile { path: string; resourcePath: string; type: AssetType; size: number; modifiedAt: string; dimensions?: FileFacts['dimensions'] }
/** An RTF's folder, which is the asset: the absolute path of its .rtf file, which may not exist, and every file in it. */
export interface RtfDirectory { project: string; files: RtfFolderFile[] }
/** One asset; a sequence's facts are the total size of its files and those of its first and newest frames. An RTF is
 * its folder: its resource and resourcePath are the folder's, and its facts the total size of its files and the newest
 * time. Reports from before version 3 list an RTF as its .rtf file, without a directory. */
export interface ReportAsset extends FileFacts {
  id: string; category: AssetCategory; status: string; resource: string; resourcePath: string; type: AssetType;
  scope: 'game' | 'common' | 'other-game' | 'outside'; requiredBy: AssetDeclaration[]; sequence?: AssetSequence; directory?: RtfDirectory;
  /** The path of the report folder the asset is in; reports from before version 5 have none. */
  folder?: string;
}
/** The kinds of *Data.json entries that can declare an asset, as rss_declare.KINDS in egt_gda_sync/sync names them. */
export type DeclarationKind = 'Image' | 'ImageSequence' | 'AudioEvent' | 'Font' | 'Rtf' | 'Element' | 'Movie' | 'IData' | 'RawFile';
export type DeclarationValue = string | number | boolean;
/** How the game declares a kind of entries: the descriptors of the game folder that can hold a new one, the fields of an
 * entry in the order the descriptors write them, the ids its entries have and one for the new entry, and for each other
 * field, how many entries have it, its values, the most common first, and its default. */
export interface DeclarationKindOptions {
  kind: DeclarationKind; list: string; fields: string[]; required: string[]; entries: number; descriptors: string[];
  ids: string[]; id: string | null;
  values: Record<string, { default: DeclarationValue | null; used: number; values: [DeclarationValue, number][] }>;
}
/** The resolution and language of an ImageSequence entry, which a Movie entry made of its frames copies. */
export interface MovieVariant { resolution?: string; language?: string }
/** An FFmpeg encoder that the movie maker offers (egt_gda_sync/assets/movie_maker.py ENCODERS): the file extensions it
 * writes, the first the default, its quality option (a CRF, or an MPEG q:v quantizer; lower is better) with its range and
 * default, and its default keyframe interval. */
export interface MovieEncoderOption {
  id: MovieEncoder; name: string; extensions: string[]; quality: 'crf' | 'q:v';
  minQuality: number; maxQuality: number; defaultQuality: number; gopSize: number;
}
/** How an image sequence can be made into a movie (LibraryService.movie_options): a new RSS key and a path for it, the
 * descriptors that can declare it, its suggested format, the sequence's timing, and the encoders. */
export interface MovieOptions {
  /** One for each ImageSequence entry of the sequence's id with its frames: the movie gets a Movie entry for each. */
  variants: MovieVariant[]; id: string;
  /** The id, resolution and language of every entry of the game: a new entry must not have all three of one. */
  keys: [string, string | null, string | null][]; path: string; descriptors: string[]; formats: MovieFormat[]; movieFormat: MovieFormat;
  sequenceId: string | null; frameTime: number; fps: number; loopCount: number; loopTo: number | null; frames: number;
  language: string | null; resolution: string | null;
  /** The source's picture, without a packed alpha mask, and the largest width or height it can be scaled to. */
  width: number; height: number; maxSize: number;
  encoders: MovieEncoderOption[]; encoder: MovieEncoder; maxGopSize: number;
  /** The FFmpeg command of each encoder and extension, with {size}, {rate}, {quality}, {gopSize} and {output} to fill
   * in, and the packed frame size of each format of formats. */
  ffmpeg: { arguments: Record<MovieEncoder, Record<string, string[][]>>; sizes: Partial<Record<MovieFormat, string>> };
}
/** An image sequence that a movie can be recreated from, and whether the movie was likely made of it. */
export interface MovieSource { asset: string; name: string; resource: string; frames: number; match: boolean }
/** How a movie can be recreated (LibraryService.recreate_movie_options): the sequences it can be made from, the chosen
 * source (the movie's own asset id for its own frames), the movie as it is now, and the source's frame rate. Every
 * encoder is offered: one that does not write the movie's file type makes a new file. */
export interface RecreateMovieOptions extends Omit<MovieOptions, 'id' | 'keys' | 'descriptors' | 'language' | 'resolution' | 'variants'> {
  sources: MovieSource[]; source: string; current: MovieFacts; currentFormat: MovieFormat; sourceFps: number;
  /** For the movie's own frames, their packed alpha layout: the declared one, or else the one found in them; null when
   * they are opaque, and for an image sequence. */
  frameFormat: MovieFormat | null;
  /** path is the movie's, relative to the game folder; resource relative to the resources folder; declared whether any
   * Movie entry names it. */
  resource: string; declared: boolean;
  languages: (string | null)[]; resolutions: (string | null)[];
}
/** A packed alpha layout: the mask as large as the picture beside it, or turned a quarter clockwise and scaled to a width
 * and the picture's height, to its right. */
/** A packed alpha layout; halpha_rotated_16_10 is the game engine's rotated one, read by the frame's width. */
export type MovieAlphaFormat = 'valpha' | 'valpha-top' | 'halpha' | 'halpha-left' | `halpha-rotated-${number}` | 'halpha_rotated_16_10';
export type MovieFormat = MovieAlphaFormat | 'opaque';
export type MovieEncoder = 'h264' | 'hevc' | 'mpeg2' | 'mpeg4';
/** How an asset that no descriptor declares can be declared: the paths its entry names, and the kinds that can, the
 * usual one first. */
export interface DeclarationOptions {
  paths: string[]; kinds: DeclarationKindOptions[];
  /** The resolutions and languages that the game's entries of every kind use, with how many, the most common first. */
  choices: Record<'resolution' | 'language' | 'integration', [string, number][]>;
}
/** A view that uses the RssKeys of an asset: its asset id in the asset report (null when the report does not list it),
 * its path, name, and the elements that use them, each with the ids it uses. */
export interface AssetUse {
  asset: string | null; path: string; resource: string; name: string;
  elements: { index: number; id: string; type: string; keys: string[] }[];
}
/** A folder the assets of an asset report are in: the game folder, another folder directly in the resources folder
 * that holds declared files, such as ../common, or one outside the resources folder. relative is its path from the game
 * folder. */
export interface AssetFolder { path: string; relative: string; kind: 'game' | 'common' | 'other-game' | 'shared' | 'outside'; assets: number }
export interface AssetReportSummary extends RssSyncRun, Record<AssetCategory, number> {
  assets: number; size: number; types: Partial<Record<AssetType, number>>; otherGame?: number;
  /** The assets of each library section; reports from before version 6 have none. */
  sections?: Partial<Record<AssetSection, number>>;
}
export interface AssetReportStatus { reportPath: string | null; version?: number | null; summary: AssetReportSummary | null }
export interface AssetReport {
  version: number; workspace: RssSyncWorkspace; summary: AssetReportSummary; assets: ReportAsset[];
  descriptors: { name: string; path: string; type: string; declarations: number; resources: number }[];
  /** The folders its assets are in, the game folder first; reports from before version 5 have none. */
  folders?: AssetFolder[];
}

/** A run of an RTF's text: text, an image or a video's first frame (null when it does not exist), a paytable
 * figure that the game computes, or a variable that the game fills in, with the value the project names for it. A run
 * with a style is drawn in that style instead of its section's. */
export type RtfRun = { style?: string } & (
  | { text: string }
  | { image: string | null; id: string; found: boolean; scale: number }
  | { video: string | null; id: string; found: boolean; frames: number; fps: number; scale: number }
  | { figure: string; ids?: string[]; count?: number; multiplier?: number }
  | { variable: string; value?: string }
);
/** A text section of a page: its rectangle in page pixels, alignment, whether its text wraps, its style, and its
 * default text in each language, of its texts for different game settings (variants). */
export interface RtfSection {
  id: string; x: number; y: number; w: number; h: number; horizontal: 'left' | 'center' | 'right'; vertical: 'top' | 'middle' | 'bottom';
  wrap: boolean; style: string; effect?: string; variants: number;
  texts: Record<string, { case?: string; runs: RtfRun[] }>;
}
/** A text style: its font face and weight, size in page pixels, one fill color or a gradient from top to bottom, outline,
 * shadow, and the advance between letters and lines in pixels. Colors are CSS hex. */
export interface RtfStyle {
  face: string; weight: number; size: number; fill: string[]; letterSpacing: number; lineSpacing: number;
  outline?: { color: string; width: number }; shadow?: { color: string; x: number; y: number; blur: number };
}
/** The pages of an RTF as the preview endpoint lays them out; a page's color is the one the RTF Tool outlines its
 * sections with. */
export interface RtfLayoutPage extends Omit<RtfPage, 'sections'> { color?: string; sections: RtfSection[] }
export interface RtfLayout { languages: string[]; pages: RtfLayoutPage[]; styles: Record<string, RtfStyle> }

/** Dashboard files keep their owning workspace so matching paths in different games remain distinct. */
export interface DashboardAsset extends ComparedAsset { workspaceId: string; workspaceName: string }
export interface DashboardResponse {
  assets: DashboardAsset[]; workspaces: (WorkspaceEntry & { missingFolders: FolderKey[]; error?: string })[];
  activity: Activity[]; scannedAt: string; warnings: string[];
}

/** The GDA sync: a workspace's game resources compared with its GDA folder, in a background process. A file in the
 * game folder that no descriptor declares is "supplementary" and not compared; reports from earlier versions do not
 * count them. */
export type RssCategory = 'identical' | 'missing' | 'different' | 'invalid' | 'supplementary';
export interface RssSyncSummary { compared: number; identical: number; identicalMipOnly: number; missing: number; different: number; invalid: number; supplementary?: number }
/** The counts that every successful run's summary has. */
export type RssSyncCount = Exclude<keyof RssSyncSummary, 'supplementary'>;
export interface RssSyncRun { state: 'succeeded' | 'failed'; startedAt: string; finishedAt: string; error?: string }
/** One finished run in a workspace's history, read from its report file; only a successful run has counts. */
export interface RssSyncHistoryEntry extends RssSyncRun { summary?: RssSyncSummary; workspace?: RssSyncWorkspace; descriptors?: number; file: string }
export interface RssSyncHistory { workspaceId: string; workspace: RssSyncWorkspace; history: RssSyncHistoryEntry[] }
export interface RssSyncStatus {
  workspaceId: string; reportPath: string | null; running: boolean; startedAt: string | null;
  progress: { phase: 'descriptors' | 'index' | 'hashing' | 'compare' | 'images' | 'matches'; done: number; total: number } | null;
  lastRun: RssSyncRun | null; comparedAt: string | null; summary: RssSyncSummary | null;
}
/** A GDA file named like the resource. An image's has its match, how likely it shows the same picture; reports from
 * before version 6 have none. */
export interface RssGdaFile { tree: 'game' | 'common'; path: string; absolutePath: string; match?: ImageEvaluation }
/** How the image matching judges a game image and a GDA image (docs/image_compare/implementation.md). */
export type ImageMatchType = 'exact_file' | 'exact_pixels' | 'near_duplicate' | 'transformed_duplicate' | 'visually_similar'
  | 'semantically_similar' | 'different' | 'uncertain';
/** Each algorithm that ran on a pair: its value, such as pHash's Hamming distance, and the probability it gives alone.
 * SIFT does not apply to images with too few keypoints. */
export interface ImageAlgorithms {
  sha256: { equal: boolean };
  pixels?: { equal: boolean; size?: [number, number]; gdaSize?: [number, number]; ddsMipsOnly?: boolean };
  phash?: { hamming: number; probability: number };
  dhash?: { hamming: number; probability: number };
  ssim?: { value: number; probability: number };
  sift?: { keypoints: [number, number]; applicable?: false; goodMatches?: number; inliers?: number; coverage?: number;
    transform?: 'homography' | 'similarity'; probability?: number };
  clip?: { cosine: number; probability: number };
  dinov2?: { cosine: number; probability: number };
  /** A movie's: the offset in seconds at which the GDA movie's frames best match, with how many frames overlap there,
   * the mean gray difference of those frames, and how much the durations differ. */
  alignment?: { offset: number; frames: number; gdaFrames: number };
  mad?: { value: number; probability: number };
  duration?: { difference: number; seconds: number; gdaSeconds: number; probability: number };
}
/** A pair's probability of matching, 0.0 to 100.0 (null when an image cannot be decoded), its type, its algorithms, and
 * the algorithm whose result ended the comparison early. */
export interface ImageEvaluation {
  probability: number | null; matchType: ImageMatchType; algorithms: ImageAlgorithms; stoppedBy?: 'sha256' | 'pixels' | 'ssim'; error?: string;
}
/** A GDA image that may be the same picture as a game image, and what found it. */
export interface ImageCandidate extends RssGdaFile, ImageEvaluation {
  sameName: boolean; foundBy: ('name' | 'sha256' | 'pixels' | 'phash' | 'clip' | 'dinov2' | 'frames')[];
}
/** A compared image's best probability and type among the GDA images verified, and its possible matches: those from the
 * run's threshold, most likely first. */
export interface ImageMatch { probability: number | null; matchType: ImageMatchType; candidates: number; matches: ImageCandidate[]; error?: string }
/** How a run matched images: its settings, whether it could use the GPU algorithms, its counts, and any error. */
export interface ImageCompareReport {
  version: number; settings: { multithreading: boolean; workers: number; useGpu: boolean; matchThreshold: number };
  gpu: { requested: boolean; available?: boolean; device?: string; reason?: string };
  counts: Partial<Record<'images' | 'exact' | 'searched' | 'gdaImages' | 'decoded' | 'undecodable' | 'candidates' | 'pairs' | 'possibleMatches', number>>;
  error?: string;
}
export interface RssResource {
  id: string; category: RssCategory; status: string; resource: string; resourcePath: string; scope: 'game' | 'common' | 'outside';
  gdaFiles: RssGdaFile[];
  requiredBy: AssetDeclaration[]; mipOnly?: boolean;
  /** An image's matching with the GDA's images by their contents. */
  imageMatch?: ImageMatch;
  /** A compared movie's matching with the GDA's movies, in the shape of an image's (egt_gda_sync/assets/movies.py). */
  movieMatch?: ImageMatch;
  /** An image sequence is one resource: resource is its first frame path, often a {N-M} range, and its status is
   * that of its frames. Its gdaFiles are the GDA file of each frame that has one. */
  sequence?: RssSequence;
  /** An RTF is one resource, its folder: resource and resourcePath are the folder's, and its gdaFiles the GDA folders
   * that hold a .rtf file named like its own, closest first, which Sync makes the game's folder a copy of. It has the
   * pages of the game's RTF and of the closest GDA one, or why they cannot be read. Reports from before version 5 list
   * an RTF's files one by one. */
  directory?: RssRtfDirectory; rtf?: RtfFacts; rtfError?: string; gdaRtf?: RtfFacts; gdaRtfError?: string;
  /** A view, a .json file of the game's v folder: what it and its closest GDA file draw. Reports from before version 7
   * have no views. */
  view?: ViewFacts; viewError?: string; gdaView?: ViewFacts; gdaViewError?: string;
}
/** What syncing an RTF does to one of its files: nothing to an identical one, copy a changed one or one that only the
 * GDA folder has ("added"), and delete one that only the game has ("removed"). */
export type RtfChange = 'identical' | 'changed' | 'added' | 'removed';
/** A file of an RTF, by its path in the folder: its game file and the GDA folder's, null when only the other has it.
 * An RTF that is not compared lists its game files without a change. */
export interface RssRtfFile { path: string; resourcePath: string | null; gdaPath?: string | null; change?: RtfChange; mipOnly?: boolean }
/** An RTF's .rtf file, the closest GDA folder's, and every file of both folders. */
export interface RssRtfDirectory { project: string; gdaProject: string | null; files: RssRtfFile[] }
export interface RssRectangle { x: number; y: number; w: number; h: number }
/** One frame of an image sequence: one file of its range. A frame whose file is not compared is "skipped". */
export interface RssFrame {
  category: RssCategory | 'skipped'; status: string; resource: string; resourcePath: string; gdaFiles: RssGdaFile[];
  mipOnly?: boolean; source?: RssRectangle; imageMatch?: ImageMatch; movieMatch?: ImageMatch;
}
/** A file the GDA sync report names, as POST /api/rss-sync/details describes it: only an error when it does not exist.
 * A font also has its coverage of each character list the request named. */
export interface RssFileDetails {
  size?: number; modifiedAt?: string; dimensions?: { width: number; height: number; format: string; mipmaps?: number };
  dimensionsError?: string; error?: string; font?: FontFacts; fontError?: string; coverage?: FontCoverage[];
  movie?: MovieFacts; movieError?: string;
}
/** A frame as SequencePreview plays it: the absolute path of its image, null when it has none, and the part it shows. */
export interface PreviewFrame { file: string | null; source?: RssRectangle }
/** loopCount 0 repeats forever; each loop after the first starts at frame loopTo. A guessed sequence is numbered
 * supplementary images that no descriptor declares, so it has no id and plays with guessed settings. */
export interface RssSequence {
  id: string | null; guessed?: boolean; frameTime: number; loopCount: number; loopTo: number | null; paths: string[]; frames: RssFrame[];
}
/** The workspace settings a run used, named as in workspace.json, with defaults filled in. Reports from before version 6
 * have no image matching settings. */
export interface RssSyncWorkspace {
  id: string; game_name: string; game_path: string; gda_path: string; common_gda_path: string | null;
  extensions: string[]; resource_paths: string[]; ignore_dds_mips: boolean;
  multithreading?: boolean; use_gpu?: boolean; image_match_threshold?: number;
}
/** A run's report file. Its summary starts with the run's state and times; a failed run's file holds only those and the
 * workspace settings, which are the report's only copy of the settings the run used. Reports from earlier versions keep
 * the times at the top level instead. */
export interface RssSyncReport {
  version: number; workspace: RssSyncWorkspace; run: RssSyncRun;
  startedAt?: string; finishedAt?: string;
  descriptors?: { name: string; path: string; type: string; declarations: number; resources: number }[];
  summary?: RssSyncSummary & Partial<RssSyncRun>;
  imageCompare?: ImageCompareReport;
  differences?: RssResource[]; identical?: RssResource[];
}
export interface Session { token: string; version: string; autoShutdownOnClose: boolean; platform: string }
/** resources counts the report rows a GDA sync copy synced: a sequence is one, however many of its files were copied.
 * Applying report rows also counts the invalid rows whose declarations were removed and the supplementary rows deleted. */
export interface SyncResult {
  copied: string[]; resources?: number; removed?: number; deleted?: number;
  failures: { name: string; message: string }[]; bytes: number; library: LibraryResponse;
}

/** A view, a .json file of a game's v folder that the game's view elements draw on a screen of its resolution: its
 * name, how many elements of each type it has, how many are hidden or draw an image, and the elements whose resources
 * cannot be found or drawn. */
export interface ViewFacts {
  name: string; resolution: { width: number; height: number }; elements: number; types: Record<string, number>;
  hidden: number; images: number; missing: { id: string; type: string; keys: string[]; reason: string }[]; missingCount: number;
  resourcesError?: string;
}
/** An element of a view as GET /api/rss-sync/view describes it: what it draws, the corners of the area it covers on the
 * screen, the area that takes touches of a button, and why it draws nothing. runtime: an image the game sets; touchOnly:
 * a button without images. */
export interface ViewElement {
  index: number; id: string; type: string; keys: string[]; hidden: boolean; drawn: boolean;
  position: [number, number]; size: [number, number]; corners: [number, number][]; touchArea?: [number, number][];
  file?: string; source?: number[]; reason?: string; frames?: number; frameTime?: number; movie?: boolean; runtime?: boolean;
  touchOnly?: boolean; style?: string; fontSize?: number; page?: string; alpha?: number;
  /** The element's color, red, green, blue and alpha, which tints and fades what it draws, when it has one. */
  color?: [number, number, number, number];
  /** A Text element's font, by its file and id, and the sample text it draws: its size, its matrix with the fit box's
   * shrink, as SVG's matrix(a b c d e f), and the corners it covers. */
  font?: string; fontId?: string;
  text?: { sample: string; width: number; height: number; font: string; vertical: boolean; matrix: [number, number, number, number, number, number]; corners: [number, number][] };
  /** An Anim's image sequence: how many times it plays (the element's loopCount, or else the sequence's; 0 repeats
   * forever), the frame later loops start at, and each frame's file and source rectangle. Every element's placement is
   * its matrix for its size (an Anim's first frame's), as SVG's matrix(a b c d e f), and its alignment's share of a
   * frame's size. */
  loopCount?: number | null; loopTo?: number | null; sequence?: { file: string; source?: [number, number, number, number] }[];
  placement?: { matrix: [number, number, number, number, number, number]; alignment: [number, number] };
}
/** A view's elements; revision names the file's contents, which moving its elements must start from. */
export interface ViewLayout { name: string; resolution: { width: number; height: number }; elements: ViewElement[]; revision?: string; resourcesError?: string }
/** A view drawn with others on one screen: its file, name and facts. */
export interface ViewLayer { file: string; name: string; facts: ViewFacts }

/** A dry run of an asset move or RssKey rename; Apply must echo its fingerprint. */
export interface ChangeEdit {
  id: string; start: number; end: number; line: number; field: string; old: string; new: string;
  category: string; selected: boolean;
}
export interface ChangePlan {
  files: { source: string; target: string; mode: 'copy' | 'move' | 'reuse'; size: number; sha256: string }[];
  edits: Record<string, ChangeEdit[]>;
  blockers: { code: string; message: string; files: string[] }[];
  warnings: { code: string; message: string; files: string[] }[];
  revisions: Record<string, string>; fingerprint: string;
}
export interface MoveRequest { assets?: string[]; folder?: string; target: string; name?: string }
/** Immediate folders on disk under the selected destination, including empty folders. */
export interface MoveFolderList { path: string; exists: boolean; folders: { name: string; path: string }[] }
export interface RenameKeyRequest { kind: string; key: string; newKey: string; excluded?: string[] }
