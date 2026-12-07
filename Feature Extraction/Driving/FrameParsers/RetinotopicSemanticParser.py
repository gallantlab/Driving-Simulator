import numpy
from datetime import datetime
from typing import Optional, List, Tuple, Callable

from Driving.FrameParsers.FrameParserBase import FrameParser
from Driving.FrameParsers import SemanticParser
from Driving.SemanticCategories import SemanticCategories
from Driving.FrameParsers.RetinotopicParser import MAX, MIN


class RetinotopicSemanticParser(SemanticParser):
	"""
	Retinotopic semantics, sorta similar to the gaze semantics, but covers whole screen.
	Divides the screen into a set of boxes and counts the fraction each box that's each category
	Is a set of pyramid of boxes
	Note gaze should be scaled to the frame size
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
					AddRect(( x0,  y0,  x1,  y1))
					AddRect((-x0,  y0, -x1,  y1))
					AddRect(( x0, -y0,  x1, -y1))
					AddRect((-x0, -y0, -x1, -y1))
					y0 += stepSize
					y1 += stepSize
				x0 += stepSize
				x1 += stepSize
				y0 = -halfStep
				y1 = halfStep

		return list(set(rectangles))


	@staticmethod
	def visualizeWeights(weights: numpy.ndarray, steps: [List, Tuple] = (24, 48, 96, 192),
						 height: int = 300, width: int = 400, coverage: float = 1.5, categories = SemanticCategories) -> numpy.ndarray:
		"""
		Given a (collapsed) weight vector, makes weight makes by summing weights on each pixel
		@param weights: 	weight vector
		@param steps: 		list of step sizes used to generate these features
		@param height: 		height of frame
		@param width: 		width of frame
		@param coverage:	coverage used to generate the boxes
		@param categories:	enum of categories to use
		@return: [height, width, nSemanticCategories] weights
		"""
		nSemanticCategories = int(max(categories) + 1)
		rectangles = RetinotopicSemanticParser.GenerateRectangleBounds(steps, width, height, coverage)
		if (len(rectangles) * nSemanticCategories != weights.shape[0]):
			raise ValueError('Weights is a different size than number of rectangles')

		leftMost = 100
		rightMost = 0
		topMost = 0
		bottomMost = 100
		for rectangle in rectangles:
			if rectangle[0] < leftMost:
				leftMost = rectangle[0]
			if rectangle[2] > rightMost:
				rightMost = rectangle[2]
			if rectangle[1] < bottomMost:
				bottomMost = rectangle[1]
			if rectangle[3] > topMost:
				topMost = rectangle[3]

		fullWidth = rightMost - leftMost
		fullHeight = topMost - bottomMost
		visual = numpy.zeros([fullHeight, fullWidth, nSemanticCategories])

		for j in range(len(rectangles)):
			rectangle = rectangles[j]
			# [left, bottom, right, top]
			t = rectangle[3] - bottomMost
			b = rectangle[1] - bottomMost
			r = rectangle[2] - leftMost
			l = rectangle[0] - leftMost
			if ((t == b) or (l == r)):  # is off screen
				continue
			for category in range(nSemanticCategories):
				featureIndex = j * nSemanticCategories + category
				visual[b:t, l:r, category] += weights[featureIndex]

		return visual


	def __init__(self, logFileName: str, frameFolder: str, gaze: numpy.ndarray,
				 gazeFPS: Optional[int] = None, stepSizes: tuple = (24, 48, 96, 192),
				 coverage: float = 1.5, otherFrameParser: FrameParser = None, legacyParser = False,
				 logParser = None, categories = SemanticCategories, preprocess: Optional[Callable[[numpy.ndarray], None]] = None):
		"""
		Constructor
		@param logFileName:			str, name of condensed log file
		@param frameFolder: 		str, folder of frames
		@param gaze:				2d array of gaze location, assumed to be scaled to the frame size
		@param gazeFPS:				float?, fps of gaze, if none, assumed to be same as the frames
		@param stepSizes: 			tuple<int+>, pixel size of divisions to use in the pyramid
		@param coverage:			float?, coverage used to generate the boxes
		@param otherFrameParser:	FrameParser?, an existing frame parser that has a logParser
		@param legacyParser:		use legacy parser in python 3?
		@param logParser:			DemoLogParser? already constructed parser
		@param categories:			enum, enum for semantic categories
		@param preprocess:			function to preprocess images in memory in place, if any
		"""
		super(RetinotopicSemanticParser, self).__init__(logFileName, frameFolder, otherFrameParser, legacyParser, logParser, categories, preprocess)
		self.gaze = gaze
		self.gazeFPS = gazeFPS if gazeFPS is not None else self.logParser.FPS
		self.stepSizes = stepSizes
		self.coverage = coverage


	def ParseRetinotopicSemantics(self, stepSizes: Optional[Tuple] = None,
								  threshold: float = 0, coverage: Optional[float] = None) -> numpy.ndarray:
		"""
		Parses the retinotopic semantic content using a pyramid of division sizes. All steps are
		centered on the gaze such that there is a box around the gaze.
		Values are integrated across TRs
		@param stepSizes: 	tuple<int+>?, pixel size of divisions to use in the pyramid, if none uses the one store, if given, overwrites it
		@param threshold: 	float, soft thresholding for values as a percent of the box size
		@param coverage:	float?, coverage used to generate the boxes, if None uses the stored one
		@return:
		"""
		if not self.framesList:
			self.GetFramesList()
		im = self.ReadFrame(0)
		height = im.shape[0]
		width = im.shape[1]

		if stepSizes is None:
			stepSizes = self.stepSizes
		else:
			self.stepSizes = stepSizes

		if coverage is None:
			coverage = self.coverage
		else:
			self.coverage = coverage

		if (numpy.max(self.gaze[:, 0]) > width):
			print('Warning: gaze goes beyond frame width')
		if (numpy.max(self.gaze[:, 1]) > height):
			print('Warning: gaze goes beyond frame height')

		rectangles = RetinotopicSemanticParser.GenerateRectangleBounds(stepSizes, width, height, coverage)
		nRectangles = len(rectangles)
		nFeatures = nRectangles * self.nSemanticCategories

		scale = float(self.gazeFPS) / self.logParser.FPS  # number of eyetracking points per frame
		if scale < 1:
			raise ValueError("Eyetracking is slower than frames?")

		out = numpy.zeros([self.logParser.nTRs, nFeatures])
		frames = None
		gaze = None
		start = datetime.now()
		for TR in range(self.logParser.nTRs):
			frameStart = int(TR * self.logParser.FPS * 2.0045)
			frameEnd = int((TR + 1) * self.logParser.FPS * 2.0045)
			frames = self.ParseFrames(frameStart, frameEnd, frames)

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
					if ((t == b) or (l == r)):		# is off screen
						continue
					pixelThreshold = (rectangle[2] - rectangle[0]) ** 2 * threshold
					thisBox = frames[frame, b:t, l:r]
					for category in range(self.nSemanticCategories):
						featureIndex = j * self.nSemanticCategories + category
						pixels = numpy.sum(thisBox == category)
						pixels -= pixelThreshold
						out[TR, featureIndex] += pixels if pixels > 0 else 0

			out[TR, :] /= (nFrames * 0.1)  # normalizer changes if number of frames include blinks

			now = datetime.now()
			elapsed = (now - start).total_seconds()
			print('{}/{} TRs parsed in {:.2f}s est {:.2f}s remaining'.format(TR + 1, self.logParser.nTRs,
																	 		 elapsed, elapsed * (self.logParser.nTRs - TR - 1) / (TR + 1)), end = '\r')
		return out


	def VisualizeWeights(self, weights) -> numpy.ndarray:
		"""
		Given a (collapsed) weight vector, makes weight makes by summing weights on each pixel.
		Wraps the static method
		@param weights: 	weight vector
		@return: [height, width, nSemanticCategories] weight visualization
		"""
		if not self.framesList:
			self.GetFramesList()
		im = self.ReadFrame(0)
		height = im.shape[0]
		width = im.shape[1]

		return RetinotopicSemanticParser.visualizeWeights(weights, self.stepSizes, height, width, self.coverage)