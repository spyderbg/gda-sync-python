// Egt::Game::AlphaFamily::BigWinView (NordicTaleView/Views/BigWinView.h/.cpp): the big win's coins eruption
// animation, with its sound, and the major and grand prizes' animations with the prize (FormatPrize, from the stakes and
// paytables the view manager sets). Each prize's animation is a movie in two parts: its alpha part fades in, then its
// opaque RGB body (…_body) plays, and the view covers the screen (IsOpaqueFullScreen) until it ends.

import { ILocalization } from '@game/engine/Game/RuntimeImport/ILocalization';

import { IAudioApi, type IAudioPlayback } from '@game/engine/Game/RuntimeImport/IAudioApi';
import { Unless } from '@game/engine/GameCore/Common/Defensive';
import type { int, uint32_t } from '@game/engine/GameCore/Common/Types';
import type { Runtime } from '@game/engine/GameCore/RuntimeAccess';
import { make_sentinel, sentinel } from '@game/hat_libs/egt_hpp/sentinel';
import * as tweeny from '@game/hat_libs/tweeny/tweeny';
import { AnimElement } from '@game/engine/GameVideoCtrl/ViewElements/AnimElement';
import type { ElementsList } from '@game/engine/GameVideoCtrl/ViewElements/ElementsList';
import { TextElement } from '@game/engine/GameVideoCtrl/ViewElements/TextElement';
import { ERoundTags } from '@game/alpha_family/libs/AlphaFamily/Math/Common/Common.data';
import { ECurrencyPrize, type FigureId, type PaytableCoefficients } from '@game/alpha_family/libs/AlphaFamily/Views/IInfoView.bridge';
import { IBigWinView, IBigWinViewEvents } from '@game/alpha_family/libs/AlphaFamily/Views/IOverlayViews.bridge';
import { BaseView } from '@game/alpha_family/libs/AlphaFamilyVideoCtrl/BaseView';

const BigWinViewId = 'BigWinView';

const SoundCoinsEruptionId = 'SOUND_BIG_WIN_COINS_ERUPTION';
const SoundCoinsEruptionEndId = 'SOUND_BIG_WIN_COINS_ERUPTION_END';
const AnimCoinEruptionId = 'anim_coins_eruption';

const AnimWinPrizeMajorId = 'anim_win_prize_major';
const AnimWinPrizeMajorBodyId = 'anim_win_prize_major_body';
const AnimWinPrizeGrandId = 'anim_win_prize_grand';
const AnimWinPrizeGrandBodyId = 'anim_win_prize_grand_body';

function PlayAlphaMoviePart(elements: ElementsList, alphaId: string, bodyId: string) {
  const alpha = elements.Get(alphaId, AnimElement);
  const body = elements.Get(bodyId, AnimElement);
  body.SetHidden(true);
  body.Stop();
  alpha.SetHidden(false);
  alpha.Stop();
  alpha.Rewind();
  alpha.Play();
}

function PlayRgbMovieBody(elements: ElementsList, alphaId: string, bodyId: string) {
  const alpha = elements.Get(alphaId, AnimElement);
  const body = elements.Get(bodyId, AnimElement);
  alpha.SetHidden(true);
  alpha.Stop();
  body.SetHidden(false);
  body.Stop();
  body.Rewind();
  body.Play();
}

const TextWinPrizeId = 'text_win_prize';

const FrameDuration: tweeny.duration_t = Math.trunc(1000 / 24); // 1frames * 41ms;
const MajorPrizeAlphaAnimationDuration: tweeny.duration_t = FrameDuration * 21;
const MajorPrizeFullAnimationDuration: tweeny.duration_t = 5000;
const GrandPrizeAlphaAnimationDuration: tweeny.duration_t = FrameDuration * 21;
const GrandPrizeFullAnimationDuration: tweeny.duration_t = 5000;

const ElementsAllIds = [
  AnimCoinEruptionId,
  AnimWinPrizeMajorId,
  AnimWinPrizeMajorBodyId,
  AnimWinPrizeGrandId,
  AnimWinPrizeGrandBodyId,
  TextWinPrizeId];
const ElementsMajorPrizeIds = [
  AnimWinPrizeMajorId, TextWinPrizeId];
const ElementsGrandPrizeIds = [
  AnimWinPrizeGrandId, TextWinPrizeId];

enum EMode {
  None,
  CoinsEruption,
  MajorPrize,
  GrandPrize,
}

export class BigWinView extends BaseView implements IBigWinView {
  protected readonly m_events = new IBigWinViewEvents();

  private m_mode = EMode.None;
  private m_isOpaqueFullScreen = false;

  private m_sentinel = new sentinel();
  private m_actionMajorPrize = new tweeny.tween_action();
  private m_actionGrandPrize = new tweeny.tween_action();

  private m_coinsEruptionPlayback: IAudioPlayback | null = null;

  private m_betPerLine = 1;
  private m_lines = 1;
  private m_paytables: Map<ECurrencyPrize, PaytableCoefficients> = new Map();

  constructor() {
    super(BigWinViewId);
  }

  // IControlView
  SetEnabled(enabled: boolean) {
    super.SetEnabled(enabled);
  }

  SetVisible(visible: boolean) {
    super.SetVisible(visible);
  }

  SetFocused(focused: boolean) {
    super.SetFocused(focused);
  }

  SetSkin(skin: string) {
    super.SetSkin(skin);
  }

  // BaseView
  Init(runtime: Runtime) {
    super.Init(runtime);

    this.RuntimeAdd(IBigWinView, this);
    this.RuntimeAdd(IBigWinView.Events, this.m_events);

    this.InitElementsList(BigWinViewId, () => {
      this.OnElementsListLoaded();
    });

    return true;
  }

  Deinit() {
    this.DeinitElementsList();
    if (this.m_coinsEruptionPlayback && this.m_coinsEruptionPlayback.IsPlaying()) {
      this.m_coinsEruptionPlayback.Stop();
      this.m_coinsEruptionPlayback = null;
      this.RuntimeGet(IAudioApi).Play(SoundCoinsEruptionEndId);
    }
    this.RuntimeRemove(IBigWinView);
    this.RuntimeRemove(IBigWinView.Events);

    super.Deinit();
  }

  Process() {
    super.Process();
    if (Unless(this.m_elementsList.IsLoaded())) return;

    switch (this.m_mode) {
      case EMode.CoinsEruption:
        {
          const animCoinEruption = this.m_elementsList.Get(AnimCoinEruptionId, AnimElement);
          if (!animCoinEruption.IsPlaying()) {
            this.m_events.animatingDone.Post();
          }
        }
        break;
      case EMode.MajorPrize: // [[fallthrough]]
      case EMode.GrandPrize: // [[fallthrough]]
      case EMode.None: // [[fallthrough]]
      default: break;
    }
  }

  IsOpaqueFullScreen() {
    return true && this.IsVisible() && this.m_isOpaqueFullScreen &&
      ((this.m_mode === EMode.MajorPrize) || (this.m_mode === EMode.GrandPrize));
  }

  private OnElementsListLoaded() {
    this.m_elementsList.SetHidden(true, ElementsAllIds);
    this.InitAnimations();
    this.AdjustBigWinMode();
  }

  private InitAnimations() {
    this.m_sentinel = make_sentinel();

    // major prize
    {
      const alphaMajorPrize = tweeny.delay(MajorPrizeAlphaAnimationDuration);
      alphaMajorPrize.on_begin.connect(() => {
        this.m_isOpaqueFullScreen = false;
      });
      alphaMajorPrize.on_end.connect(() => {
        this.m_isOpaqueFullScreen = true;
        PlayRgbMovieBody(this.m_elementsList, AnimWinPrizeMajorId, AnimWinPrizeMajorBodyId);
      });
      this.m_actionMajorPrize =
        tweeny.together([tweeny.delay(MajorPrizeFullAnimationDuration), alphaMajorPrize], this.m_sentinel);
      this.m_actionMajorPrize.on_begin.connect(() => {
        PlayAlphaMoviePart(this.m_elementsList, AnimWinPrizeMajorId, AnimWinPrizeMajorBodyId);
        this.UpdatePrizeText();

        this.m_elementsList.SetHidden(false, ElementsMajorPrizeIds);
      });
      this.m_actionMajorPrize.on_end.connect(() => {
        this.m_isOpaqueFullScreen = false;
        this.m_elementsList.SetHidden(true, ElementsAllIds);

        this.m_events.animatingDone.Post();
      });
    }
    // grand prize
    {
      const alphaGrandPrize = tweeny.delay(GrandPrizeAlphaAnimationDuration);
      alphaGrandPrize.on_begin.connect(() => {
        this.m_isOpaqueFullScreen = false;
      });
      alphaGrandPrize.on_end.connect(() => {
        this.m_isOpaqueFullScreen = true;
        PlayRgbMovieBody(this.m_elementsList, AnimWinPrizeGrandId, AnimWinPrizeGrandBodyId);
      });
      this.m_actionGrandPrize =
        tweeny.together([tweeny.delay(GrandPrizeFullAnimationDuration), alphaGrandPrize], this.m_sentinel);
      this.m_actionGrandPrize.on_begin.connect(() => {
        PlayAlphaMoviePart(this.m_elementsList, AnimWinPrizeGrandId, AnimWinPrizeGrandBodyId);
        this.UpdatePrizeText();

        this.m_elementsList.SetHidden(false, ElementsGrandPrizeIds);
      });
      this.m_actionGrandPrize.on_end.connect(() => {
        this.m_isOpaqueFullScreen = false;
        this.m_elementsList.SetHidden(true, ElementsAllIds);

        this.m_events.animatingDone.Post();
      });
    }
  }

  private AdjustBigWinMode() {
    if (Unless(this.m_elementsList.IsLoaded())) return;

    switch (this.m_mode) {
      case EMode.None:
        {
          this.m_elementsList.SetHidden(true, ElementsAllIds);
          if (this.m_coinsEruptionPlayback && this.m_coinsEruptionPlayback.IsPlaying()) {
            this.m_coinsEruptionPlayback.Stop();
            this.m_coinsEruptionPlayback = null;
            this.RuntimeGet(IAudioApi).Play(SoundCoinsEruptionEndId);
          }
        }
        break;
      case EMode.CoinsEruption:
        {
          const animCoinEruption = this.m_elementsList.Get(AnimCoinEruptionId, AnimElement);
          animCoinEruption.Stop();
          animCoinEruption.Rewind();
          animCoinEruption.Play();
          animCoinEruption.SetHidden(false);

          this.m_coinsEruptionPlayback = this.RuntimeGet(IAudioApi).Play(SoundCoinsEruptionId);
        }
        break;
      case EMode.MajorPrize:
        {
          this.UpdatePrizeText();
          tweeny.start(this.m_actionMajorPrize, 'BigWinView/MajorPrize');
        }
        break;
      case EMode.GrandPrize:
        {
          this.UpdatePrizeText();
          tweeny.start(this.m_actionGrandPrize, 'BigWinView/GrandPrize');
        }
        break;
    }
  }

  // IBigWinView
  ApplyPhase(_todo_useSpecificType: string) {}

  Clear() {
    this.m_mode = EMode.None;
    this.AdjustBigWinMode();
  }

  ShowAnimation(roundTag: ERoundTags) {
    switch (roundTag) {
      case ERoundTags.BigWin:
        this.m_mode = EMode.CoinsEruption;
        this.AdjustBigWinMode();
        break;
      case ERoundTags.MajorSymbolPrize:
        this.m_mode = EMode.MajorPrize;
        this.AdjustBigWinMode();
        break;
      case ERoundTags.GrandSymbolPrize:
        this.m_mode = EMode.GrandPrize;
        this.AdjustBigWinMode();
        break;
      default: break;
    }

    this.m_events.animating.Post();
  }

  SetStakes(totalBet: number, lines: number) {
    this.m_betPerLine = lines !== 0 ? Math.trunc(totalBet / lines) : totalBet;
    this.m_lines = lines;
  }

  SetPaytables(
    paytables: Map<ECurrencyPrize, PaytableCoefficients>,
    _scatterFigures: Set<FigureId>,
    _figureNames: Map<FigureId, string>,
    _gameMultipliers: uint32_t[],
  ) {
    this.m_paytables = paytables;
  }

  private FormatPrize(figId: FigureId, count: int) {
    let winBase = 0;
    if (this.m_paytables.has(ECurrencyPrize.Credits)) {
      const paytable = this.m_paytables.get(ECurrencyPrize.Credits)!;
      const winCoefficients = paytable.get(figId);
      if (winCoefficients !== undefined) {
        winBase = winCoefficients[count];
      }
    } else if (this.m_paytables.has(ECurrencyPrize.CoinsSpinEnergy)) {
      const paytable = this.m_paytables.get(ECurrencyPrize.CoinsSpinEnergy)!;
      const winCoefficients = paytable.get(figId);
      if (winCoefficients !== undefined) {
        winBase = winCoefficients[count];
      }
    }
    const prizeInCents = winBase * this.m_betPerLine * this.m_lines;
    return this.RuntimeGetConst(ILocalization).FormatNumber(prizeInCents);
  }

  private UpdatePrizeText() {
    if (Unless(this.m_elementsList.IsLoaded())) return;

    const [figId, count] = ((): [FigureId, int] => {
      switch (this.m_mode) {
        case EMode.MajorPrize: return [36, 2];
        case EMode.GrandPrize: return [37, 3];
        case EMode.None:
        case EMode.CoinsEruption:
        default: return [0, 0];
      }
    })();
    if (count === 0) return;

    this.m_elementsList.Get(TextWinPrizeId, TextElement).SetText(this.FormatPrize(figId, count));
  }
}
