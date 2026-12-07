// Copyright (c) 2017 Computer Vision Center (CVC) at the Universitat Autonoma
// de Barcelona (UAB).
//
// This work is licensed under the terms of the MIT license.
// For a copy, see <https://opensource.org/licenses/MIT>.

#pragma once

#include "Containers/Array.h"

class ACarlaPlayerState;
class APlayerStart;
class FSensorDataView;
class FString;
class UAgentComponent;
class USensorDescription;
struct FVehicleControl;

/// Stub left in place of the carla_server API wrapper.
class FCarlaServer
{
public:

  enum ErrorCode {
    Success,
    TryAgain,
    Error
  };

  explicit FCarlaServer(uint32 WorldPort, uint32 TimeOutInMilliseconds);

  ~FCarlaServer();

  ErrorCode Connect();

  ErrorCode ReadNewEpisode(FString &IniFile, bool bBlocking);

  ErrorCode SendSceneDescription(
      const FString &MapName,
      const TArray<APlayerStart *> &AvailableStartSpots,
      const TArray<USensorDescription *> &SensorDescriptions,
      bool bBlocking);

  ErrorCode ReadEpisodeStart(uint32 &StartPositionIndex, bool bBlocking);

  ErrorCode SendEpisodeReady(bool bBlocking);

  ErrorCode ReadControl(FVehicleControl &Control, bool bBlocking);

  ErrorCode SendSensorData(const FSensorDataView &Data);

  ErrorCode SendMeasurements(
      const ACarlaPlayerState &PlayerState,
      const TArray<const UAgentComponent *> &Agents,
      bool bSendNonPlayerAgentsInfo);
};
