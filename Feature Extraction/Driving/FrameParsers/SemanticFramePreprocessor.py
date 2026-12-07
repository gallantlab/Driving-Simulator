import os
from glob import glob
from typing import Optional, Dict

import numpy
from skimage.io import imread, imsave
from skimage.transform import resize

from Driving.NavigationDemoLogParser import NavigationDemoLogParser
from Driving.SemanticCategories import SemanticCategories, DisplayedPromptType, PROMPT_TYPE_TO_SEMSEG_CATEGORY

folder = os.path.split(__file__)[0]
SEMSEG_TEMPLATE = imread(os.path.join(folder, 'Learning semseg template.png'))[:, :, 0] # only red channel matters

class SemanticsPreprocessor(object):
	"""
	Adds HUD semantic segmentation to the frames
	"""
	def __init__(self, demoLog: [str, NavigationDemoLogParser]):
		"""
		Constructor
		@param demoLog:		name or already constructed object of corresponding xml log
		"""
		self.logParser: Optional[NavigationDemoLogParser]
		if (type(demoLog) == str):
			self.logParser = NavigationDemoLogParser(demoLog, autoParse = True)
		else:
			self.logParser = demoLog

		self.masks: Optional[Dict] = None


	def ConvertFrame(self, image: numpy.ndarray, prompt: Optional[int] = None, showNavInfo: bool = False):
		"""
		Operate in-place on this numpy array to update its contents
		@param image: 		image to operate on
		@param prompt:		prompt type on this frame, if any
		@param showNavInfo:	is the navigation HUD being shown?
		@return:
		"""
		red = image[:, :, 0]

		red[self.masks[SemanticCategories.Speedometer]] = int(SemanticCategories.Speedometer)

		if (prompt is not None):
			red[self.masks[19]] = prompt

		if (showNavInfo):
			for category in [SemanticCategories.Target, SemanticCategories.DirectionArrow,
							 SemanticCategories.Minimap, SemanticCategories.CompassAndStreetName,
							 SemanticCategories.VisitedCounter]:
				red[self.masks[category]] = category


	def ConvertFrames(self, inFolder: str, outFolder: Optional[str] = None):
		"""
		Converts the frames
		@param inFolder:	folder containing the frames
		@param outFolder:	output folder, if None, convert frames in-place
		@return:
		"""
		if outFolder is None:
			outFolder = inFolder
		frames = glob(os.path.join(inFolder, '*'))
		frames.sort()
		if (not os.path.exists(outFolder)):
			os.makedirs(outFolder)

		size = imread(frames[0]).shape[:2]

		template = resize(SEMSEG_TEMPLATE, size, preserve_range = True)
		self.masks = {}
		for i in range(16, 23):
			self.masks[i] = template == i

		# prompts are displayed for two seconds
		prompt = 0	# number of frames to write prompt segmentation
		calculatedPromptType = SemanticCategories.Prompt

		for i in range(len(frames)):
			# check if there is a new prompt
			# this block is for parsing with logs before prompt info is in the demo logs
			if (prompt < 1):
				if ((self.logParser.destinations[i] > -1) and (self.logParser.destinations[i - 1] == -1)):
					prompt = self.logParser.FPS * 2 + 1
					calculatedPromptType = SemanticCategories.GoToPrompt
				elif ((self.logParser.destinations[i - 1] > -1) and i > 0):
					if (self.logParser.destinations[i] == -1):
						prompt = self.logParser.FPS * 2 + 1
						calculatedPromptType = SemanticCategories.ArrivedPrompt
					elif (self.logParser.destinations[i] < -1):
						prompt = self.logParser.FPS * 2 + 1
						calculatedPromptType = SemanticCategories.LostPrompt
			else:
				prompt -= 1

			promptType = calculatedPromptType if prompt > 0 else None

			# in new logs, prompt type exists and will override the manual calculations
			try:
				if (self.logParser.displayedPrompt[i] != DisplayedPromptType.NoData):
					promptType = PROMPT_TYPE_TO_SEMSEG_CATEGORY[self.logParser.displayedPrompt[i]]
			except:	# old logs don't have displayed prompt recordings
				pass

			image = imread(frames[i])

			try:
				self.ConvertFrame(image, promptType, self.logParser.isShowingHelp[i])
			except:	# old logs don't have help
				self.ConvertFrame(image, promptType, False)

			outName = os.path.join(outFolder, os.path.split(frames[i])[-1])
			imsave(outName, image, check_contrast = False)


class LearningSemanticPreprocessor(SemanticsPreprocessor):
	"""
	Adds in learning HUD categories
	"""

	def ConvertFrame(self, image: numpy.ndarray, prompt: Optional[int] = None, showNavInfo: bool = True):
		"""
		Operate in-place on this numpy array to update its contents
		@param image: 		image to operate on
		@param prompt:		prompt type on this frame, if any
		@param showNavInfo:	hard-coded to true
		@return:
		"""
		super(LearningSemanticPreprocessor, self).ConvertFrame(image, prompt, True)
