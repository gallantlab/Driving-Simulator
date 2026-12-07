from typing import List, Optional
import numpy
import enum
from scipy.stats import mode

from .NavigationDemoLogParser import NavigationDemoLogParser, Element

class PlayerCircuitState(enum.IntEnum):
	"""
	EPlayerCircuitState
	"""
	WrongDirection = -2
	OffCourse = -1
	NoCourse = 0
	OnCourse = 1


class CircuitDemoLogParser(NavigationDemoLogParser):
	"""
	For parsing circuit running results
	"""

	def __init__(self, fileName, nTRs = -1, integratedEyetracking = True, autoParse = True):
		"""
		Constructor
		@param fileName:
		@param nTRs:
		@param integratedEyetracking:
		@param autoParse:
		"""
		super(CircuitDemoLogParser, self).__init__(fileName, nTRs, integratedEyetracking, False)

		self.circuitState : List[int] = []

		if autoParse:
			self.Parse()


	def ParseFrame(self, frame: Element, number: int) -> None:
		"""
		Overridden and parses individual frames
		@param frame:
		@param number:
		@return:
		"""
		super(CircuitDemoLogParser, self).ParseFrame(frame, number)

		experimentData = frame.find('Circuit-Running')

		self.circuitState.append(int(experimentData.find('IsOnCourse').text))


	def GetPlayerCircuitState(self, nTRs: Optional[int] = None):
		"""
		Get TR state of subject driving on track. TR values determined by most common value of frames in the TR
		@param nTRs:	number of TRs in trial
		@return:	array<int> of player state, for interpretation see EPlayerCircuitState
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		state = numpy.ones(nTRs, dtype = numpy.int32) * -1
		for i in range(nTRs):
			start = self.firstTRFrame + i * self.FPS * 2
			end = self.firstTRFrame + (i + 1) * self.FPS * 2
			state[i] = mode(self.circuitState[start:end]).mode[0]

		return state


	def GetRawPlayerCircuitState(self):
		"""
		Get frame-by-frame player circuit state
		@return: 	1d array<int> circuit state
		"""
		nFrames = self.nTRs * self.FPS * 2
		return numpy.array(self.circuitState[self.firstTRFrame:(self.firstTRFrame + nFrames)])