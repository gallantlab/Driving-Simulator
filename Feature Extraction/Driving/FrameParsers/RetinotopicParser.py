import numpy
from datetime import datetime
from typing import Optional, List, Tuple

from Driving.FrameParsers.FrameParserBase import FrameParser
from Driving.FrameParsers import SemanticParser, DepthParser, SceneStructureParser


def MAX(a, b):
	"""
	Guaranteed max function without possible stupid numpy aliasing as in ipy notebook
	@return: a > b ? a : b
	"""
	if a > b:
		return a
	return b


def MIN(a, b):
	"""
	Guaranteed min function without possible stupid numpy aliasing as in ipy notebook
	@return: a < b ? a : b
	"""
	if a < b:
		return a
	return b


class RetinotopicParser(object):
	"""
	A generic base class for parsing frames based on gase location.
	Divides the screen into retinotopic boxes, and parses the contents in each box separately.
	Is a pyramid of boxes. Note gaze should be scaled to the frame size.
	"""

	@staticmethod
	def GenerateRectangleBounds(stepSizes: [List, Tuple], width: int, height: int, coverage: float = 1.0) -> List[tuple]:
		"""
		Generates bounds for rectangles for the retinotopic semantic pyramids
		Rectangles are centered on (width / 2, height / 2) but are not guaranteed to have no negative indices
		@param stepSizes: 	tuple/list<int+>, pixel sizes for the step
		@param width: 		int, frame width in pixels
		@param height: 		int, frame height in pixels
		@param coverage:	float, how far should the boxes go as a fraction of the frame size
		@return: list<tuple> [left, bottom, right, top] bounds of rectangles in the frame space
		"""
		rectangles = []
		halfWidth = int(width / 2)
		halfHeight = int(height / 2)

		def AddRect(rectangle: Tuple[int, int, int, int]):
			"""
			Add a rectangle to the list of rectangles if not already in there
			@param rectangle: kittacorner (x0, y0, x1, y1) bounds
			@return:
			"""
			thisRect = rectangle
			if rectangle[2] < rectangle[0]:
				thisRect = (rectangle[2], rectangle[3], rectangle[0], rectangle[1])
			if thisRect[3] < thisRect[1]:
				thisRect = (thisRect[0], thisRect[3], thisRect[2], thisRect[1])
			if thisRect not in rectangles:
				rectangles.append((thisRect[0] + halfWidth,
								   thisRect[1] + halfHeight,
								   thisRect[2] + halfWidth,
								   thisRect[3] + halfHeight))

		for stepSize in stepSizes:
			halfStep = int(stepSize / 2)
			x0 = - halfStep
			y0 = - halfStep
			x1 = halfStep
			y1 = halfStep
			while x0 < (width * coverage / 2):
				while y0 < (height * coverage / 2):
					AddRect((x0, y0, x1, y1))
					AddRect((-x0, y0, -x1, y1))
					AddRect((x0, -y0, x1, -y1))
					AddRect((-x0, -y0, -x1, -y1))
					y0 += stepSize
					y1 += stepSize
				x0 += stepSize
				x1 += stepSize
				y0 = -halfStep
				y1 = halfStep

		return list(set(rectangles))


	@staticmethod
	def MakeSemanticParser(gaze: numpy.ndarray, logFileName: str, frameFolder: str,
						   gazeFPS: int, legacyParser = False) -> 'RetinotopicParser':
		"""
		Makes a retinotopic semantic parser. Set retinotopy values when you actually parse
		@param gaze:			2d array of gaze location, assumed to be scaled to the frame size
		@param logFileName: 	str, log file name for the run
		@param frameFolder: 	str, path to folder containing rendered frames
		@param gazeFPS:			int, fps of gaze data
		@param legacyParser: 	bool, use legacy parser?
		@return:
		"""
		return RetinotopicParser(SemanticParser(logFileName, frameFolder, legacyParser = legacyParser), gaze, gazeFPS)


	@staticmethod
	def MakeDepthParser(gaze: numpy.ndarray, logFileName: str, frameFolder: str,
						gazeFPS: int, legacyParser = False) -> 'RetinotopicParser':
		"""
		Makes a retinotopic semantic parser. Set retinotopy values when you actually parse
		@param gaze:			2d array of gaze location, assumed to be scaled to the frame size
		@param logFileName: 	str, log file name for the run
		@param frameFolder: 	str, path to folder containing rendered frames
		@param gazeFPS:			int, fps of gaze data
		@param legacyParser: 	bool, use legacy parser?
		@return:
		"""
		return RetinotopicParser(DepthParser(logFileName, frameFolder, legacyParser = legacyParser), gaze, gazeFPS)

	@staticmethod
	def MakeSceneStructureParser(gaze: numpy.ndarray, logFileName: str, depthFolder: str,
								 normalsFolder: str, gazeFPS: int, legacyParser = False) -> 'RetinotopicParser':
		"""
		Makes a retinotopic semantic parser. Set retinotopy values when you actually parse
		@param gaze:			2d array of gaze location, assumed to be scaled to the frame size
		@param logFileName: 	str, log file name for the run
		@param depthFolder: 	str, path to folder containing depth frames
		@param normalsFolder:	str, path to folder containing surface normal frames
		@param gazeFPS:			int, fps of gaze data
		@param legacyParser: 	bool, use legacy parser?
		@return:
		"""
		return RetinotopicParser(SceneStructureParser(logFileName, depthFolder, normalsFolder, legacyParser = legacyParser), gaze, gazeFPS)


	def __init__(self, frameParser: FrameParser, gaze: numpy.ndarray,
				 gazeFPS: Optional[int] = None, stepSizes: tuple = (24, 48, 96, 192),
				 coverage: float = 1.5):
		"""
		Constructor
		@param frameParser:	frameparser object that gets features
		@param gaze:		2d array of gaze location, assumed to be scaled to the frame size
		@param gazeFPS:		float?, fps of gaze, if none, assumed to be same as the frames
		@param stepSizes: 	tuple<int+>, pixel size of divisions to use in the pyramid
		@param coverage:	float?, coverage used to generate the boxes
		"""
		self.gaze = gaze
		self.gazeFPS = gazeFPS if gazeFPS is not None else frameParser.logParser.FPS
		self.stepSizes = stepSizes
		self.coverage = coverage
		self.frameParser = frameParser


	def ParseFeatures(self, stepSizes: Optional[Tuple] = None,
					  threshold: float = 0.0, coverage: Optional[float] = None) -> numpy.ndarray:
		"""
		Parses features using the frameparser
		@param stepSizes: 	tuple<int+>?, pixel size of divisions to use in the pyramid, if none uses the one store, if given, overwrites it
		@param threshold: 	float, soft thresholding for values as a percent of the box size
		@param coverage:	float?, coverage used to generate the boxes, if None uses the stored one
		@return: [TR x features] array
		"""
		if stepSizes is None:
			stepSizes = self.stepSizes
		else:
			self.stepSizes = stepSizes

		if coverage is None:
			coverage = self.coverage
		else:
			self.coverage = coverage

		frame = self.frameParser.ReadFrame(0)
		height = frame.shape[0]
		width = frame.shape[1]

		if (numpy.max(self.gaze[:, 0]) > width):
			print('Warning: gaze goes beyond frame width')
		if (numpy.max(self.gaze[:, 1]) > height):
			print('Warning: gaze goes beyond frame height')

		rectangles = RetinotopicParser.GenerateRectangleBounds(stepSizes, width, height, coverage)
		nRectangles = len(rectangles)
		nFeatures = nRectangles * self.frameParser.nFeaturesPerPixel
		out = numpy.zeros([self.frameParser.logParser.nTRs, nFeatures])

		scale = float(self.gazeFPS) / self.frameParser.logParser.FPS  # number of eyetracking points per frame
		if scale < 1:
			raise ValueError("Eyetracking is slower than frames?")

		frames = None
		gaze = None
		start = datetime.now()
		for TR in range(self.frameParser.logParser.nTRs):
			frameStart = int(TR * self.frameParser.logParser.FPS * 2.0045)
			frameEnd = int((TR + 1) * self.frameParser.logParser.FPS * 2.0045)
			frames = self.frameParser.ParseFrames(frameStart, frameEnd, frames)

			eyetrackStart = int(TR * self.gazeFPS * 2.0045)
			eyetrackEnd = int((TR + 1) * self.gazeFPS * 2.0045)
			gaze = self.gaze[eyetrackStart:eyetrackEnd, :]

			nFrames = 0.0
			for i in range(gaze.shape[0]):
				frame = int(i / scale)
				if numpy.any(numpy.isnan(gaze[i, :])):
					continue
				nFrames += 1

				# retinotopically place the boxes
				xOffset = int(gaze[i, 0] - width / 2)
				yOffset = int(gaze[i, 1] - height / 2)

				for j in range(len(rectangles)):
					rectangle = rectangles[j]
					# [left, bottom, right, top]
					t = MIN(MAX(rectangle[3] + yOffset, 0), height)
					b = MAX(MIN(rectangle[1] + yOffset, height), 0)
					l = MIN(MAX(rectangle[0] + xOffset, 0), width)
					r = MAX(MIN(rectangle[2] + xOffset, width), 0)
					if ((t == b) or (l == r)):  # is off screen
						continue
					pixelThreshold = (rectangle[2] - rectangle[0]) ** 2 * threshold
					thisBox = frames[frame, b:t, l:r]

					featureIndexStart = j * self.frameParser.nFeaturesPerPixel
					featureIndexEnd = featureIndexStart + self.frameParser.nFeaturesPerPixel

					features = self.frameParser.ParseFeatures(thisBox) - pixelThreshold
					features[features < 0] = 0
					out[TR, featureIndexStart:featureIndexEnd] += features

			out[TR, :] /= (nFrames * 0.1)

			now = datetime.now()
			elapsed = (now - start).total_seconds()
			print('{}/{} TRs parsed in {:.2f}s est {:.2f}s remaining'.format(TR + 1, self.frameParser.logParser.nTRs,
																			 elapsed, elapsed * (self.frameParser.logParser.nTRs - TR - 1) / (TR + 1)), end = '\r')
		return out
