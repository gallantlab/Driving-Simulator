import sys
from glob import glob

from skimage.io import imread
from typing import List

DemoLogParser = None

if sys.version_info.major == 2:
	from Driving.DrivingDemoLogParser import DrivingDemoLogParser
	DemoLogParser = DrivingDemoLogParser
	LegacyParser = DrivingDemoLogParser
else:
	from Driving.DrivingDemoLogParserBase import DrivingDemoLogParserBase
	from Driving.DrivingDemoLogParser import DrivingDemoLogParser
	DemoLogParser = DrivingDemoLogParserBase
	LegacyParser = DrivingDemoLogParser


class FrameParser(object):
	"""
	base class for reading in a bunch of frames
	"""
	def __init__(self, logFileName, frameFolder, otherFrameParser = None, legacyParser = False, logParser = None):
		"""
		Constructor
		@param legacyParser: 		bool, if in python 3, use the legacy parser?
		@param logFileName:			str, log file associated with the run
		@param frameFolder: 		str, folder containing the rendered frames
		@param otherFrameParser:	FrameParser?, an existing frame parser that has a logParser
		@param logParser:			DemoLogParser? already constructed parser
		"""
		if otherFrameParser is not None:
			self.logParser = otherFrameParser.logParser
		elif logParser is not None:
			self.logParser = logParser
		else:
			if legacyParser:
				self.logParser = LegacyParser(logFileName)
			else:
				self.logParser = DemoLogParser(logFileName)
		if (sys.version_info.major == 3) and logFileName is not None:	# this is the base parser and does not auto-parse
			self.logParser.Parse()
		self.frameFolder = frameFolder
		self.framesList = None						# list of all frames
		self.s3 = frameFolder[:3] == 's3:'
		if self.s3:
			path = self.frameFolder[5:]
			bucket = path.split('/')[0]
			import cottoncandy
			self.cloud = cottoncandy.get_interface(bucket)
			self.folder = path[(len(bucket) + 1):]


	def GetFramesList(self):
		"""
		Reads in list of frames
		@return:
		"""
		if self.s3:
			self.framesList = self.cloud.glob(self.folder + '/*')
			if self.framesList[0].startswith(self.folder):
				self.framesList = self.framesList[1:]
		else:
			self.framesList = glob(self.frameFolder + '/*')

		nFrames = self.logParser.FPS * self.logParser.nTRs * 2
		self.framesList.sort()
		self.framesList = self.framesList[self.logParser.firstTRFrame:(self.logParser.firstTRFrame + nFrames)]


	def ReadFrame(self, index):
		"""
		Reads the index-th frame from self.frameslist
		@param index: 	int, idnex
		@return: 	numpy array of image
		"""
		if (self.framesList is None):
			self.GetFramesList()

		if self.s3:
			return imread(self.cloud.download_stream(self.framesList[index]).content)
		else:
			return imread(self.framesList[index])


	def ParseFrames(self, start, end, frames = None):
		"""
		Interface for generically parsing a set of frames
		@param start: 	int, start index
		@param end: 	int, end index
		@param frames: 	3D array?, array to write data into, if None, make a new one
		@return:
		"""
		raise NotImplementedError


	def ParseFeatures(self, data, destination = None):
		"""
		Interface for generic feature parsing from a frame/subframe
		Intended to be overridden
		@param data: 			2D numpy array of frame
		@param destination:		array?, if not None, writes data into this
		@return: 	1D numpy array of features corresponding to that chunk
		"""
		raise NotImplementedError


	@property
	def nFeaturesPerPixel(self):
		"""
		Interface for the max number of features that can be parsed out of each pixel
		Intended to be overridden
		@return: int
		"""
		raise NotImplementedError


	def GetFeatureNames(self) -> List[str]:
		"""
		Gets a list of names for the features that this parser returns
		@return:
		"""
		raise NotImplementedError