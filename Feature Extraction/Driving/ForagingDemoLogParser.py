from typing import List, AnyStr, Optional, Iterable, Dict
import numpy
from .NavigationDemoLogParser import NavigationDemoLogParser, etree, Element
from . import Geometry


class ForagingDemoLogParser(NavigationDemoLogParser):
	"""
	Parses things from the foraging experiment
	"""

	def __init__(self, fileName, nTRs = -1, integratedEyetracking = False, autoParse: bool = True):
		"""
		Constructor
		@param fileName:
		@param nTRs:
		@param integratedEyetracking:
		"""
		super().__init__(fileName, nTRs, integratedEyetracking)
		self.targets: List[Optional[Dict[int, bool]]] = []			# possible targets on each frame and whether the subject has found it
		self.targetValues: List[Optional[Dict[int, int]]] = []		# values of targets on this trial
		self.numTargetsFound: List[Optional[int]] = []				# number of targets found on each frame, None between trials
		self.numToCollect: List[Optional[int]] = []					# number of targets the subject needs to collect, None between trials

		if (autoParse):
			self.Parse()

	def ParseFrame(self, frame: Element, number: int) -> None:
		"""
		Overridden and parases individual frames
		@param frame:
		@param number:
		@return:
		"""
		super().ParseFrame(frame, number)

		numToCollect = int(frame.find('Num-To-Collect').text)
		targets = frame.findall('Target')
		targetStates = None
		numFound = None
		targetValues = None
		if (targets is not None):
			targetStates = {}
			targetValues = {}
			numFound = 0
			for target in targets:
				id = int(target.attrib['id'])
				isFound = int(target.attrib['Found']) > 0
				points = int(target.attrib['Value'])
				if (isFound):
					numFound += 1
				targetStates[id] = isFound
				targetValues[id] = points
		self.targets.append(targetStates)
		self.targetValues.append(targetValues)
		self.numToCollect.append(numToCollect)
		self.numTargetsFound.append(numFound)