// Egt::Game::AlphaFamily::Stub::StubExitGameView (AlphaFamilyAutomationView/Views/StubExitGameView.h): the automation's IExitGameView.

import { IExitGameView, type IExitGameViewEvents } from '@game/alpha_family/libs/AlphaFamily/Views/IExitGameView.bridge';
import { StubView } from '../Components/StubView';

export class StubExitGameView extends StubView<IExitGameView, IExitGameViewEvents> implements IExitGameView {
  constructor() {
    super(IExitGameView);
  }

  StartPresentingExit(_exitSource: string) {
    this.m_events!.finishedPresentingExit.Post();
  }
}
