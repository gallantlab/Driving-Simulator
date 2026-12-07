from typing import Optional, Callable, List

import numpy

from Driving.FrameParsers.FrameParserBase import FrameParser
from Driving.SemanticCategories import SemanticCategories, SemanticCategoryList


class SemanticParser(FrameParser):
	"""
	Parses those semantic segmentation outputs
	"""

	def __init__(self, logFileName, frameFolder, otherFrameParser = None, legacyParser = False, logParser = None, categories = SemanticCategories,
				 preprocess: Optional[Callable[[numpy.ndarray], None]] = None):
		"""
		Constructor
		@param logFileName:			str, log file associated with the run
		@param frameFolder: 		str, folder containing the rendered frames
		@param otherFrameParser:	FrameParser?, an existing frame parser that has a logParser
		@param legacyParser:		use legacy parser in python 3?
		@param logParser:			DemoLogParser? already constructed parser
		@param categories:			enum, enum for semantic categories
		@param preprocess:			function or callable object to preprocess images in memory in place, if any
		"""
		super(SemanticParser, self).__init__(logFileName, frameFolder, otherFrameParser, legacyParser, logParser)
		self.semanticCategories = categories
		self.preprocess = preprocess


	@property
	def nFeaturesPerPixel(self):
		"""
		For this, is the number of possible semantic categories
		@return:
		"""
		return int(max(self.semanticCategories) + 1)


	@property
	def nSemanticCategories(self):
		"""
		Number of categories (includes 1 for not categorized)
		@return:
		"""
		return int(max(self.semanticCategories) + 1)


	def ReadFrame(self, index):
		"""
		Overridden to
		@param index:
		@return:
		"""
		image = super().ReadFrame(index)
		if (self.preprocess is not None):
			self.preprocess(image)
		return image


	def ParseFrames(self, start, end, frames = None):
		"""
		Reads in a set frames
		@param start:		int, start index
		@param end:			int, end index
		@param frames:		3d array? array to write data into; if non, makes a new one
		@return:
		"""
		if (self.framesList is None):
			self.GetFramesList()

		if end >= len(self.framesList):
			end = len(self.framesList) - 1
			print('End index in frames extends beyond lends of frames list; truncating frames')

		if ((frames is None) or (frames.shape[0] != (end - start))):
			image = self.ReadFrame(0)
			frames = numpy.zeros([end - start, image.shape[0], image.shape[1]])

		for frame in range(start, end):
			frames[frame - start, :, :] = self.ReadFrame(frame)[:, :, 0]

		return frames


	def ParseFeatures(self, data, destination = None):
		"""
		Parses semantics out of a chunk of data
		@param data: 			2D numpy array<int> of semantic contents
		@param destination:		array?, if not None, writes data into this, size shoud be nFeaturesPerPixel
		@return: 1D array of  semantics
		"""
		if destination is None:
			destination = numpy.zeros(int(max(self.semanticCategories)) + 1)
		for i in range(int(max(self.semanticCategories)) + 1):
			destination[i] = numpy.sum(data == i)
		return destination


	def ParseFrameSemantics(self, threshold = 1):
		"""
		Parses the frames
		@param threshold: 	float, soft threshold for values as a percentage of the integrated pixels across a TR
		@return: [TR x features]
		"""

		out = numpy.zeros([self.logParser.nTRs, int(max(self.semanticCategories)) + 1])

		frame = self.ReadFrame(0)
		nPixels = frame.shape[0] * frame.shape[1]
		pixelThreshold = threshold / 100.0 * nPixels * self.logParser.FPS * 2

		frames = None
		for TR in range(self.logParser.nTRs):
			start = int(TR * self.logParser.FPS * 2.0045)
			end = int((TR + 1) * self.logParser.FPS * 2.0045)
			frames = self.ParseFrames(start, end, frames)
			for category in range(int(max(self.semanticCategories) + 1)):
				pixelCount = numpy.sum(frames == category)
				if pixelCount > pixelThreshold:
					out[TR, category] = (pixelCount - pixelThreshold) / (0.1 * nPixels * self.logParser.FPS * 2)	# just a normalizer
			print('{}/{} TRs parsed'.format(TR + 1, self.logParser.nTRs), end = '\r')
		return out


	def GetFeatureNames(self) -> List[str]:
		return SemanticCategoryList()

def ConvertSemSegImage(image):
	"""
	Converts a semantic segmentation image to something display-able
	@param image:
	@return:
	"""

	colors = [[0,   0,   0],		# None
		  	  [255, 183, 0],		# Buildings
			  [153, 110, 0],		# Fences
			  [255, 200, 0],		# Other/Props
			  [255, 0, 	 119],		# Pedestrians
			  [0,	204, 102],		# Poles
			  [153, 153, 153],		# Roadlines
			  [128, 64,  128],		# Roads
			  [244, 35,  232],		# Sidewalks
			  [162, 212, 0],		# Vegetation
			  [140, 0,   255],		# Vehicles
			  [128, 64,  0],		# Walls
			  [220, 220, 0],		# Traffic signs
			  [80,  227, 0],		# Fields
			  [30,	144, 255],		# Self
			  [117, 86,  0]]		# Ground

	outImage = numpy.zeros([image.shape[0], image.shape[1], 3], numpy.uint8)

	for i in range(len(colors)):
		if len(image.shape) > 2:
			outImage[image[:, :, 0] == i, :] = colors[i]
		else:
			outImage[image[:, :] == i, :] = colors[i]

	return outImage