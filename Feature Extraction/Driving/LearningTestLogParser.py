from typing import List
from enum import IntEnum
from xml.etree.ElementTree import Element

from .NavigationDemoLogParser import NavigationDemoLogParser

class ConfidenceRating(IntEnum):
	"""
	Mirrors enum in driving software.
	"""
	NONE = 0,
	LOW = 1,
	LOW_MED = 2,
	MEDIUM = 3,
	MED_HIGH = 4,
	HIGH = 5,

	Undefined = 6


class LearningTestLogParser(NavigationDemoLogParser):
	"""
	Parses logs from the learning test sessions.
	"""
	def __init__(self, fileName: str, nTRs: int = -1, integratedEyetracking: bool = True, autoParse : bool = False):
		"""
		Constructor
		@param fileName:
		@param nTRs:
		@param integratedEyetracking:
		@param autoParse:
		"""
		super(LearningTestLogParser, self).__init__(fileName, nTRs, integratedEyetracking)

		self.confidenceRatings : List[int] = []

		if autoParse:
			self.Parse()

	def ParseFrame(self, frame: Element, number: int) -> None:
		"""
		Overridden and parses individual frames
		@param frame:
		@param number:
		@return:
		"""
		super().ParseFrame(frame, number)
		self.confidenceRatings.append(int(frame.find('Learning-Test').attrib['Confidence']))