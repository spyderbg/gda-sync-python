// Egt::Game::AlphaFamily::IExitGameView (AlphaFamily/Views/IExitGameView.bridge.h): the exit's presentation (its sound
// and a hold) before the game's state machine completes the exit.

import { Event } from '@game/engine/Core/Event';
import { Interface } from '@game/engine/GameCore/RuntimeAccess';

/// Exit presentation (audio and hold) before FSM completes Select Game.
export interface IExitGameView {
  StartPresentingExit(exitSource: string): void;
}

export class IExitGameViewEvents {
  readonly finishedPresentingExit = new Event();
}

export const IExitGameView = Object.assign(Interface<IExitGameView, IExitGameViewEvents>('IExitGameView'), {
  ExitGameSwButton: 'ExitGameSwButton',
  ExitHwButton: 'ExitHwButton',
  PendingExit: 'PendingExit',
} as const);
