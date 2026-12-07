from typing import Optional
import re
import numpy
from scipy import stats
from .NavigationDemoLogParser import NavigationDemoLogParser
from . import Geometry

class TickPosition:
	"""
	Struct used to record the actual position and view angle at each tick while driving
	"""
	def __init__(self, tick, position, view):
		"""
		Constructor
		@param tick:		int, tick number
		@param position: 	triple<float>, position
		@param view: 		triple<float>, view direction
		"""
		self.tick = tick
		self.position = position
		self.view = view

class LegacyLogParser(NavigationDemoLogParser):
	"""
	Parses the Garry's model custom log files
	and gives them the same interface as the DrivingDemoLogParser
	so I can make features easily with them.
	Basically LocationParser from the driving folder (the one made for garry's mod)
	but with an updated API
	"""
	@staticmethod
	def getTRs(TTLfileName):
		"""
		Gets the TTLs from a file
		@param TTLfileName: 	*-TTL.txt file
		@return: list of TR tick numbers
		"""
		TRs = []
		with open(TTLfileName, 'r') as TTLfile:
			while True:
				line = TTLfile.readline()
				if line == '':
					break
				tokens = line.split()
				TRs.append(int(tokens[0]))
		return TRs


	def __init__(self, positionFileName: str, TTLfileName: str, targetsFileName: str, targetLocationsFileName: str,
				 nTRs: int = -1, integratedEyetracking: bool = True):
		"""
		Constructor
		@param positionFileName:			*-position.txt file (position by ticks)
		@param TTLfileName: 				*-TTL.txt file (TTL ticks)
		@param targetsFileName: 			*-records.txt file (taxi target at each tick)
		@param targetLocationsFileName:		File with coordinates of each target in taxi
		"""

		self.TRs = numpy.array(LegacyLogParser.getTRs(TTLfileName))  # tick numbers for each TR
		self.tickOffset = None  # first tick recorded

		# read in positions
		positionFile = open(positionFileName, 'r')
		positions = []
		while True:
			line = positionFile.readline()
			if line == '':
				break
			tokens = line.split()
			tick = int(tokens[0])
			if self.tickOffset is None:
				self.tickOffset = tick
			positions.append(TickPosition(tick, (float(tokens[1]), float(tokens[2]), float(tokens[3])), (float(tokens[4]), float(tokens[5]), float(tokens[6]))))
		positionFile.close()

		self.positions = numpy.zeros([len(positions), 6])
		for i in range(len(positions)):
			pos = positions[i]
			self.positions[i, :] = numpy.array([pos.position[0], pos.position[1], pos.position[2], pos.view[0], pos.view[1], pos.view[2]])

		# placeholder for things. this is the derivative of the positions
		self.positionDiffs = None

		# read in target locations
		self.targetLocations = None  # possible targets and their positions
		self.targets = None  # actual target at each tick in time
		if targetLocationsFileName is not None:
			self.targetLocations = {}
			with open(targetLocationsFileName, 'r') as targetLocationsFile:
				while True:
					line = targetLocationsFile.readline()
					if line == '':
						break
					tokens = line.split(',')
					self.targetLocations[tokens[0]] = (float(tokens[1]), float(tokens[2]))

			self.targets = []
			with open(targetsFileName, 'r') as targetsFile:
				while True:
					line = targetsFile.readline()
					if line == '':
						break
					tokens = line.split()
					target = None
					if tokens[1] == 'Waiting':
						pass
					elif tokens[1] == 'Destination':
						target = re.sub('[0-9]+ Destination generated: ', '', line)
					elif tokens[1] == 'Distance':
						target = re.sub('[0-9]+ Distance to ', '', line)
						target = re.sub(':.+$', '', target)
					elif tokens[1] == 'Proximal':
						target = re.sub('[0-9]+ Proximal to destination ', '', line)
						target = re.sub(' [0-9]{1,3}\.[0-9].+$', '', target)
					elif tokens[1] == 'Arrived':
						target = re.sub('[0-9]+ Arrived at ', '', line)
					else:
						raise ValueError('Unexpected token')
					if target is not None:
						target = target.strip('\n')
						self.targets.append(numpy.array(self.targetLocations[target]))
					else:
						self.targets.append(numpy.array([numpy.nan, numpy.nan]))
			self.targets = numpy.vstack(tuple(self.targets))

	@property
	def nTRs(self):
		return self.TRs.shape[0]

	def GetTRLengths(self):
		"""
		Gets the length of each TR in ticks
		@return:
		"""
		nTRs = self.TRs.shape[0]
		TRLengths = numpy.zeros([nTRs - 1])
		for i in range(nTRs - 1):
			TRLengths[i] = self.TRs[i + 1] - self.TRs[i]
		return TRLengths

	def GetPlayerPositions(self, nTRs = None):
		modeTR = int(stats.mode(self.GetTRLengths())[0][0])
		TRPositions = numpy.zeros([self.TRs.shape[0], 6])
		relativeTRStart = self.TRs[0] - self.tickOffset  # the first tick is indexed non-zero, but in the current Data struct it is
		TRs = self.TRs - self.TRs[0] + relativeTRStart
		TRs = TRs.astype(int)
		for i in range(self.TRs.shape[0]):
			start = TRs[i]
			end = TRs[i + 1] if i < self.TRs.shape[0] - 1 else TRs[i] + modeTR
			thisBlock = self.positions[start:end, :]
			TRPositions[i, :] = numpy.mean(thisBlock, 0)
		return TRPositions[:, :3]

	def GetPlayerViewVectors(self, nTRs = None):
		modeTR = int(stats.mode(self.GetTRLengths())[0][0])
		TRPositions = numpy.zeros([self.TRs.shape[0], 6])
		relativeTRStart = self.TRs[0] - self.tickOffset  # the first tick is indexed non-zero, but in the current Data struct it is
		TRs = self.TRs - self.TRs[0] + relativeTRStart
		TRs = TRs.astype(int)
		for i in range(self.TRs.shape[0]):
			start = TRs[i]
			end = TRs[i + 1] if i < self.TRs.shape[0] - 1 else TRs[i] + modeTR
			thisBlock = self.positions[start:end, :]
			TRPositions[i, :] = numpy.mean(thisBlock, 0)
		return TRPositions[:, 3:]

	def GetDestinations(self, nTRs: Optional[int] = None):
		"""
		Unlike the regular log parsers, this returns the X, Y position of targets at each TR
		instead of the ID because that is not available in the garry's mod logs
		@param nTRs:
		@return:
		"""
		modeTR = int(stats.mode(self.GetTRLengths())[0][0])
		TRTargets = numpy.zeros([self.TRs.shape[0], 2])
		TRs = self.TRs - self.TRs[0]
		TRs = TRs.astype(int)
		for i in range(self.TRs.shape[0]):
			start = TRs[i]
			end = TRs[i + 1] if i < self.TRs.shape[0] - 1 else TRs[i] + modeTR
			thisBlock = self.targets[start:end, :]
			mask = numpy.all(numpy.isnan(thisBlock), axis = 1)
			thisBlock = thisBlock[~mask]
			if thisBlock.shape[0] == 0:
				TRTargets[i, :] = numpy.array([numpy.nan, numpy.nan])
			else:
				TRTargets[i, :] = thisBlock[0, :]  # I assume that this will be the same values for each TR. Can't see how they would change between numbers
		return TRTargets

	def GetVectorToTarget(self, nTRs: Optional[int] = None, allocentric: bool = False):
		positions = self.GetPlayerPositions()
		viewVectors = self.GetPlayerViewVectors()
		targets = self.GetDestinations()

		targetVector = numpy.zeros([self.TRs.shape[0], 2])
		for i in range(self.TRs.shape[0]):
			if numpy.isnan(targets[i, 0]):
				targetVector[i, :] = numpy.array([numpy.nan, numpy.nan])
				continue

			allocentricVector = targets[i, :] - positions[i, 0:2]
			if not allocentric:
				rotation = Geometry.rotationMatrix(viewVectors[i, :2], numpy.array([1, 0]))
				egocentricVector = numpy.dot(rotation, allocentricVector)
				targetVector[i, :] = egocentricVector
			else:
				targetVector[i, :] = allocentricVector
		return targetVector

	def GetIsSegment(self, nTRs: Optional[int] = None) -> numpy.ndarray:
		TRTargets = self.GetDestinations()
		segment =  numpy.isfinite(TRTargets[:, 0]).astype(numpy.int32)
		# because the wait in these old things were less than a TR
		# we treat the end TR as an interruptor
		for i in range(self.nTRs - 1):
			if TRTargets[i, 0] != TRTargets[i + 1, 0]:
				segment[i] = 0
		return segment

	def GetPlayerRotations(self, nTRs = None):
		return Geometry.VectorsToRotators(self.GetPlayerViewVectors())