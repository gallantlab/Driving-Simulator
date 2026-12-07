from typing import List, Optional
import numpy

from .NavigationDemoLogParser import NavigationDemoLogParser, Element

class TrackRunningDemoLogParser(NavigationDemoLogParser):
	"""
	For parsing track running experiment results
	"""

	def __init__(self, fileName, nTRs = -1, integratedEyetracking = True, autoParse = True):
		"""
		Constructor
		@param fileName:				str, name of file to parse
		@param nTRs:					int, number of TRs actually for this file
		@param integratedEyetracking:	bool, does this run have an integrated eyetracking calibration at the start?
		@param autoParse:				parse in constructor? used by child classes
		"""
		super(TrackRunningDemoLogParser, self).__init__(fileName, nTRs , integratedEyetracking, False)

		self.isRunningOnTrack : List[bool] = []		# is subject running on a track in this frame?
		self.numberOfVehicles : List[int] = []		# number of desired vehicles during this frame (traffic density)
		self.direction : List [int] = []			# which direction?

		if autoParse:
			self.Parse()


	def ParseFrame(self, frame: Element, number: int) -> None:
		"""
		Overridden and parses individual frames
		@param frame:
		@param number:
		@return:
		"""
		super(TrackRunningDemoLogParser, self).ParseFrame(frame, number)

		experimentData = frame.find('Track-Running')

		self.isRunningOnTrack.append(bool(int(experimentData.find('IsRunningOnTrack').text)))
		self.numberOfVehicles.append(int(experimentData.find('NumberOfVehicles').text))
		self.direction.append(int(experimentData.find('Direction').text))


	def GetTrackRunningState(self, nTRs: Optional[int] = None):
		"""
		Gets TR state of whether subject is running on the track
		@param nTRs: 	number of TRs in trial
		@return: 	array<int> -1 for not running and 0+ for direction during trial
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		state = numpy.ones(nTRs, dtype = numpy.int32) * -1
		for i in range(nTRs):
			start = self.firstTRFrame + i * self.FPS * 2
			end = self.firstTRFrame + (i + 1) * self.FPS * 2
			for frame in range(start, end):
				if (self.isRunningOnTrack[frame]):
					state[i] = self.direction[frame]  # a single TR can never have more than one destination
					break

		return state


	def GetRawTrackRunningState(self):
		"""
		Gets frame-by-frame track running state. Does not have TR arguments because that is now burnt into the logs
		@return: 1d array<bool> is running on track
		"""
		nFrames = self.nTRs * self.FPS * 2
		return numpy.array(self.isRunningOnTrack[self.firstTRFrame:(self.firstTRFrame + nFrames)])


	def GetTrafficDensity(self, nTRs: Optional[int] = None):
		"""
		Gets traffic density at each TR
		@param nTRs: 	number of TRs in trial
		@return: 	array<float> average number of vehicles asked for at each TR
		"""
		if (nTRs is None):
			nTRs = self.nTRs

		density = numpy.zeros(nTRs)
		for i in range(nTRs):
			start = self.firstTRFrame + i * self.FPS * 2
			end = self.firstTRFrame + (i + 1) * self.FPS * 2
			for frame in range(start, end):
				density[i] = numpy.mean(self.numberOfVehicles[start:end])

		return density


	def GetRawTrafficDensity(self):
		"""
		Get frame-by-frame traffic density
		@return: 1d array<int> number of desired cars
		"""
		nFrames = self.nTRs * self.FPS * 2
		return numpy.array(self.numberOfVehicles[self.firstTRFrame:(self.firstTRFrame + nFrames)])
