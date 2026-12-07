from typing import List, AnyStr, Optional
import numpy
from .DrivingDemoLogParserBase import DrivingDemoLogParserBase, etree, Element
from . import Geometry


class NavigationDemoLogParser(DrivingDemoLogParserBase):
	"""
	Parses new navigation experiment logs
	"""

	def __init__(self, fileName: str, nTRs: int = -1, integratedEyetracking: bool = True, autoParse : bool = False):
		"""
		Constructor
		@param fileName:				name of file to parse
		@param nTRs:					number of TRs actually for this file
		@param integratedEyetracking:	does this run have an integrated eyetracking calibration at the start?
		@param autoParse:				parse in constructor? used by child classes
		"""
		super(NavigationDemoLogParser, self).__init__(fileName, nTRs, integratedEyetracking)

		self.destinationLocations : List[List[float, float]] = []		# destination locations, indexed by their ID
		self.destinations : List[Optional[int]] = []					# current destination at each tick
		self.destinationNames : List[AnyStr] = []						# names of each destination
		self.isShowingHelp: List[bool] = []								# are hints currently being shown
		self.isLost: List[bool] = []									# did subject indicate that they are lost

		if autoParse:
			self.Parse()


	def ParseFrame(self, frame: Element, number: int) -> None:
		"""
		Overridden and parses individual frames
		@param frame:
		@param number:
		@return:
		"""
		super(NavigationDemoLogParser, self).ParseFrame(frame, number)

		self.destinations.append(int(frame.find('Destination').attrib['id'])) # get destination info
		self.isLost.append(True if frame.find('Lost') is not None else False)
		self.isShowingHelp.append(True if frame.find('Showing-Help') is not None else False)


	def ParseRawLog(self, data: etree) -> None:
		"""
		Parses the logfile
		@param data:				root of the element tree
		@param secondsToFirstFrame:	 seconds in the demo into which the run starts. will override what's in the log
		@return:
		"""
		super(NavigationDemoLogParser, self).ParseRawLog(data)

		# parse destinations
		destinationElements = data.find('Destinations').findall('Destination')
		destinations = []
		for destinationElement in destinationElements:
			tokens = destinationElement.text.split(',')
			destinations.append((int(destinationElement.attrib['ID']), [float(tokens[0]), float(tokens[1])], destinationElement.attrib['Name']))
		destinations.sort(key = lambda element: element[0])
		for i in range(len(destinations)):
			self.destinationLocations.append(destinations[i][1])
			self.destinationNames.append(destinations[i][2])


	def GetDestinations(self, nTRs: Optional[int] = None):
		"""
		Like GetPlayerPositions, but for the destination. If at least one frame in a TR has a destination, it will be set for the entire TR
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:		array<int>, id of destination at each TR
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		destinations = numpy.ones(nTRs, dtype = numpy.int32) * -1
		for i in range(nTRs):
			start = int(self.firstTRFrame + i * self.FPS * 2.0045)
			end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
			for frame in range(start, end):
				if (self.destinations[frame] > -1):
					destinations[i] = self.destinations[frame]	# a single TR can never have more than one destination
					break

		return destinations


	def RawDestinations(self, nTRs: Optional[int] = None):
		"""
		Gets the destinations per tick
		@param nTRs: 	int?, number of TRs supposed to be in this run
		@return: 		array<int>, id of destination at each tick
		"""
		if (nTRs is None):
			nTRs = self.nTRs
		nFrames = int(nTRs * self.FPS * 2.0045)
		return self.destinations[self.firstTRFrame:(self.firstTRFrame + nFrames)]


	def GetVectorToTarget(self, nTRs: Optional[int] = None, allocentric: bool = False):
		"""
		Gets the average vector to the destination at each TR
		@param nTRs:		int?, number of TRs supposed to be in this run
		@param allocentric:	bool, allocentric and not egocentric instead?
		@return:
		"""
		if (nTRs is None):
			nTRs = self.nTRs

		positions = self.GetPlayerPositions(nTRs)
		rotations = self.GetPlayerRotations(nTRs)
		destinations = self.GetDestinations(nTRs)					# these are the identities of the destinations

		targetVector = numpy.zeros([nTRs, 2])

		for i in range(nTRs):
			if (destinations[i] < 0):
				targetVector[i, :] = numpy.nan
				continue

			allocentricVector = self.destinationLocations[destinations[i]] - positions[i, :2]
			if allocentric:
				targetVector[i, :] = allocentricVector
			else:
				rotationMatrix = Geometry.rotationMatrix(Geometry.RotatorToVector(rotations[i, 0], rotations[i, 2])[:2], numpy.array([0, 1]))		# rotations indexed as pitch, roll, yaw
				egocentricVector = numpy.dot(rotationMatrix, allocentricVector)
				targetVector[i, :] = egocentricVector

		return targetVector


	def GetFractionBeelineDistanceRemainingAtEnd(self, nTRs: Optional[int] = None) -> float:
		"""
		For correcting path-based features at the last TR. By using fraction of beeline
		distance remaining to estimate fraction of path travelled. better than nothing or
		pretending that the end is arrival
		@param nTRs: 	number of TRs supposed to be in this run
		@return: [0-1] fraction of beeline distance remaining, -1 for not actually in a segment
		"""
		vectors = self.GetVectorToTarget(nTRs)
		if (numpy.isnan(vectors[-1, 0])):
			return -1

		lastStart = 0
		for i in range(vectors.shape[0] - 1, 1, -1):
			if numpy.isnan(vectors[i - 1, 0]):
				lastStart = i
				break

		fraction = numpy.linalg.norm(vectors[-1, :]) / numpy.linalg.norm(vectors[lastStart, :])
		if fraction <= 1:
			return fraction
		else:
			print('Warning: fraction remaining is greater than 1, return inverse as a heuristic')
			return 1 / fraction


	def GetBeelineDistanceRemainingAtEnd(self, nTRs: Optional[int] = None) -> float:
		"""
		For correcting path-based features at the last TR. Gets the absolute beeline distance
		remaining at the last TR
		@param nTRs: 	number of TRs supposed to be in this run
		@return: beeline distance remaining, -1 for not actually in a segment
		"""
		vectors = self.GetVectorToTarget(nTRs)
		if (numpy.isnan(vectors[-1, 0])):
			return -1

		return numpy.linalg.norm(vectors[-1, :])


	def GetIsSegment(self, nTRs: Optional[int] = None) -> numpy.ndarray:
		"""
		Get whether is a navigation segment or not at each TR
		@param nTRs:  number of TRs, if none will use the one stored in the parser
		@return:  array<0, 1> 0 if not a segment, 1 if yes
		"""
		destinations = self.GetDestinations(nTRs)
		isSegment = destinations > -1
		return isSegment.astype(numpy.int32)


	def GetRawIsSegment(self, nTRs: Optional[int] = None) -> numpy.ndarray:
		"""
		Get whether is a navigation segment or not at each tick
		@param nTRs:	number of TRs, if none will use the one stored in the parser
		@return:	array<0, 1> 0 if not a segment, 1 if yes
		"""
		destinations = self.RawDestinations(nTRs)
		isSegment = numpy.array(destinations) > -1
		return isSegment.astype(numpy.int32)


	def GetIsShowingHelp(self, nTRs: Optional[int] = None) -> numpy.ndarray:
		"""
		Get whether help is being displayed on the screen at each TR. If any frame
		in a TR has help shown, that TR will be marked as true
		@param nTRs:	number of TRs, if none will use the one stored in the parser
		@return: 	array<0, 1> 0 if not showing help, 1 if yes
		"""
		if (nTRs is None):
			nTRs = self.nTRs
		out = numpy.zeros(nTRs)
		rawHelp = self.GetRawIsShowingHelp(nTRs)
		for i in range(nTRs):
			start = int(i * self.FPS * 2.0045)
			end = int(start + self.FPS * 2.0045)
			if (numpy.sum(rawHelp[start:end]) > 0):
				out[i] = 1
		return out


	def GetRawIsShowingHelp(self, nTRs: Optional[int] = None) -> list:
		"""
		Get whether help is being displayed on the screen at each tick.
		@param nTRs:	number of TRs, if none will use the one stored in the parser
		@return: 	array<0, 1> 0 if not showing help, 1 if yes
		"""
		if (nTRs is None):
			nTRs = self.nTRs
		nFrames = int(nTRs * self.FPS * 2.0045)
		return self.isShowingHelp[self.firstTRFrame:(self.firstTRFrame + nFrames)]


	def GetRawIsLost(self, nTRs: Optional[int] = None) -> list:
		"""
		Get whether the lost prompt is displayed at each tick
		@param nTRs:	number of TRs, if none will use the one stored in the parser
		@return: 	array<0, 1> 0 if not showing lost, 1 if yes
		"""
		if (nTRs is None):
			nTRs = self.nTRs
		nFrames = int(nTRs * self.FPS * 2.0045)
		return self.isLost[self.firstTRFrame:(self.firstTRFrame + nFrames)]


	def GetIsLost(self, nTRs: Optional[int] = None) -> numpy.ndarray:
		"""
		Get whether the subject is lost at a TR (basically, intertrial intervals)
		in a TR has LOST shown, that TR will be marked as true
		@param nTRs:	number of TRs, if none will use the one stored in the parser
		@return: 	array<0, 1> 0 if not showing lost, 1 if yes
		"""
		if (nTRs is None):
			nTRs = self.nTRs
		out = numpy.zeros(nTRs)
		rawLost = self.GetRawIsLost(nTRs)
		for i in range(nTRs):
			start = int(i * self.FPS * 2.0045)
			end = int(start + self.FPS * 2.0045)
			if (numpy.sum(rawLost[start:end]) > 0):
				out[i] = 1
		return out


	def GetLostSegments(self, nTRs: Optional[int] = None) -> numpy.ndarray:
		"""
		Get whether a segment ended with the subject being lost
		@param nTRs:  number of TRs, if none will use the one stored in the parser
		@return:  array<0, 1> 0 if not a segment or if it was successful, 1 if the segment was a lost segment
		"""
		allSegments = self.GetIsSegment(nTRs)
		lost = self.GetIsLost(nTRs)
		nTRs = allSegments.shape[0]
		out = numpy.zeros_like(allSegments)
		isLost = False
		isBeforeLost = False
		for i in range(nTRs - 1, -1, -1):
			if (lost[i] > 0):
				isLost = True
			if ((allSegments[i] == 0) and isBeforeLost):
				isLost = False
				isBeforeLost = False
			if ((allSegments[i] > 0) and isLost):
				if (allSegments[i + 1] == 0):
					isBeforeLost = True
				if(isBeforeLost):
					out[i] = 1
		return out