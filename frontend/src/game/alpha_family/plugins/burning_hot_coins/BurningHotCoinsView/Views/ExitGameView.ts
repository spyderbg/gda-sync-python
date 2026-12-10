// Egt::Game::AlphaFamily::ExitGameView (BurningHotCoinsView/Views/ExitGameView.h/.cpp): the exit's
// presentation: plays the exit sound, then tells the game when it has played, at least 800 ms and at most 1.5 s.

import { IAudioApi, type IAudioPlayback } from '@game/engine/Game/RuntimeImport/IAudioApi';
import { CountdownTimer } from '@game/engine/Game/Utils/CountdownTimer';
import { AssertUnless, Unless } from '@game/engine/GameCore/Common/Defensive';
import type { Runtime } from '@game/engine/GameCore/RuntimeAccess';
import { IExitGameView, IExitGameViewEvents } from '@game/alpha_family/libs/AlphaFamily/Views/IExitGameView.bridge';
import { BaseView } from '@game/alpha_family/libs/AlphaFamilyVideoCtrl/BaseView';

const ExitGameViewId = 'ExitGameView';
const SoundExitId = 'SOUND_PANEL_SUPREME_COMMON_GAMES_EXIT';
const MinPresentingDuration = 800;
const MaxPresentingDuration = 1500;

enum EPresentingState {
  Idle,
  InProgress,
  Finished,
}

export class ExitGameView extends BaseView implements IExitGameView {
  private readonly m_events = new IExitGameViewEvents();
  private m_presentingState = EPresentingState.Idle;
  private readonly m_exitTimer = new CountdownTimer();
  private readonly m_exitFailsafeTimer = new CountdownTimer();
  private m_exitPlayback: IAudioPlayback | null = null;

  constructor() {
    super(ExitGameViewId);
  }

  Init(runtime: Runtime) {
    if (AssertUnless(super.Init(runtime))) return false;

    this.ResetPresentingState();

    this.RuntimeAdd(IExitGameView, this);
    this.RuntimeAdd(IExitGameView.Events, this.m_events);

    return true;
  }

  Process() {
    super.Process();
    if (Unless(this.m_presentingState === EPresentingState.InProgress)) return;
    if (Unless(this.IsPresentingComplete())) return;

    this.m_events.finishedPresentingExit.Post();
    this.m_presentingState = EPresentingState.Finished;
    this.m_exitPlayback = null;
  }

  Deinit() {
    this.ResetPresentingState();

    this.RuntimeRemove(IExitGameView);
    this.RuntimeRemove(IExitGameView.Events);
    super.Deinit();
  }

  private ResetPresentingState() {
    this.m_exitTimer.Stop();
    this.m_exitFailsafeTimer.Stop();

    if (this.m_exitPlayback) {
      this.m_exitPlayback.Stop();
      this.m_exitPlayback = null;
    }

    this.m_presentingState = EPresentingState.Idle;
  }

  StartPresentingExit(_exitSource: string) {
    if (this.m_presentingState === EPresentingState.Finished) {
      this.m_presentingState = EPresentingState.Idle;
    }
    if (this.m_presentingState !== EPresentingState.Idle) return;

    this.m_exitPlayback = this.RuntimeGet(IAudioApi).Play(SoundExitId);
    this.m_exitTimer.SetDuration(MinPresentingDuration);
    this.m_exitTimer.Start();
    this.m_exitFailsafeTimer.SetDuration(MaxPresentingDuration);
    this.m_exitFailsafeTimer.Start();
    this.m_presentingState = EPresentingState.InProgress;
  }

  private IsPresentingComplete() {
    if (this.m_exitFailsafeTimer.IsExpired()) return true;

    const exitAudioDone: boolean = !this.m_exitPlayback || !this.m_exitPlayback.IsPlaying();
    return this.m_exitTimer.IsExpired() && exitAudioDone;
  }
}
