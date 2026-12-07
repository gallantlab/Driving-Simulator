// Copyright (c) 2017 Computer Vision Center (CVC) at the Universitat Autonoma
// de Barcelona (UAB).
//
// This work is licensed under the terms of the MIT license.
// For a copy, see <https://opensource.org/licenses/MIT>.

#include "Carla.h"
#include "CarlaServer.h"

FCarlaServer::FCarlaServer(const uint32 InWorldPort, const uint32 InTimeOut)
{
}

FCarlaServer::~FCarlaServer()
{
}

FCarlaServer::ErrorCode FCarlaServer::Connect()
{
  return Error;
}

FCarlaServer::ErrorCode FCarlaServer::ReadNewEpisode(FString &IniFile, const bool bBlocking)
{
  return Error;
}

FCarlaServer::ErrorCode FCarlaServer::SendSceneDescription(
    const FString &MapName,
    const TArray<APlayerStart *> &AvailableStartSpots,
    const TArray<USensorDescription *> &SensorDescriptions,
    const bool bBlocking)
{
  return Error;
}

FCarlaServer::ErrorCode FCarlaServer::ReadEpisodeStart(uint32 &StartPositionIndex, const bool bBlocking)
{
  return Error;
}

FCarlaServer::ErrorCode FCarlaServer::SendEpisodeReady(const bool bBlocking)
{
  return Error;
}

FCarlaServer::ErrorCode FCarlaServer::ReadControl(FVehicleControl &Control, const bool bBlocking)
{
  return Error;
}

FCarlaServer::ErrorCode FCarlaServer::SendSensorData(const FSensorDataView &Data)
{
  return Error;
}

FCarlaServer::ErrorCode FCarlaServer::SendMeasurements(
    const ACarlaPlayerState &PlayerState,
    const TArray<const UAgentComponent *> &Agents,
    const bool bSendNonPlayerAgentsInfo)
{
  return Error;
}
