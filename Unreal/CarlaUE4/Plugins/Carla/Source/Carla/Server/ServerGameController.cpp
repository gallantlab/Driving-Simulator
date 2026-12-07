// Copyright (c) 2017 Computer Vision Center (CVC) at the Universitat Autonoma
// de Barcelona (UAB).
//
// This work is licensed under the terms of the MIT license.
// For a copy, see <https://opensource.org/licenses/MIT>.

#include "Carla.h"
#include "ServerGameController.h"

#include "GameFramework/PlayerStart.h"

FServerGameController::FServerGameController(FDataRouter &InDataRouter)
  : ICarlaGameControllerBase(InDataRouter) {}

FServerGameController::~FServerGameController() {}

void FServerGameController::Initialize(UCarlaSettings &InCarlaSettings)
{
}

APlayerStart *FServerGameController::ChoosePlayerStart(
    const TArray<APlayerStart *> &AvailableStartSpots)
{
  return (AvailableStartSpots.Num() > 0 ? AvailableStartSpots[0] : nullptr);
}

void FServerGameController::RegisterPlayer(AController &NewPlayer)
{
}

void FServerGameController::BeginPlay()
{
}

void FServerGameController::Tick(float DeltaSeconds)
{
}

void FServerGameController::SetPlayerStartIndex(int startIndex)
{
}
