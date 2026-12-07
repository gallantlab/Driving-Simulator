import numpy
from typing import Optional, Callable
try:
	from skimage.draw import circle
except:
	from skimage.draw import disk as circle

from Driving.FrameParsers import SemanticParser
from Driving.SemanticCategories import SemanticCategories


class GazeSemanticsParser(SemanticParser):
	"""
	Semantics of eyetracking, or, an exercise in what semantic category the subject is looking at.
	Basically only gets the semantic categories at/around fixation.
	Note gaze should be scaled to the frame size
	"""

	def __init__(self, logFileName, frameFolder, gaze, gazeFPS = None, otherFrameParser = None, legacyParser = False, logParser = None,
				 categories = SemanticCategories, preprocess: Optional[Callable[[numpy.ndarray], None]] = None):
		"""
		Constructor
		@param logFileName:			str, name of condensed log file
		@param frameFolder: 		str, folder of frames
		@param gaze:				2d array of gaze location, assumed to be scaled to the frame size
		@param gazeFPS:				float?, fps of gaze, if none, assumed to be same as the frames
		@param otherFrameParser:	FrameParser?, an existing frame parser that has a logParser
		@param legacyParser:		use legacy parser in python 3?
		@param logParser:			DemoLogParser? already constructed parser
		@param categories:			enum, enum for semantic categories
		@param preprocess:			function to preprocess images in memory in place, if any
		"""
		super(GazeSemanticsParser, self).__init__(logFileName, frameFolder, otherFrameParser, legacyParser, logParser, categories, preprocess)
		self.gaze = gaze
		self.gazeFPS = gazeFPS if gazeFPS is not None else self.logParser.FPS
		self.normalizer = 0


	def ParseGazeSemantics(self, radius = None, threshold = 0):
		"""
		Parses the semantic content around the gaze
		@param radius:		int?, pixel radius around gaze, defaults to 1/10 width
		@param threshold	float, soft thresholding for values as a percentage of the integrated frames across a TR
		@return:
		"""
		if not self.framesList:
			self.GetFramesList()
		im = self.ReadFrame(0)
		if radius is None:
			radius = int(im.shape[1] / 10)
		height = im.shape[0]
		width = im.shape[1]

		if (numpy.max(self.gaze[:, 0]) > width):
			print('Warning: gaze goes beyond frame width')
		if (numpy.max(self.gaze[:, 1]) > height):
			print('Warning: gaze goes beyond frame height')

		self.normalizer = numpy.pi * radius * radius

		pixelThreshold = threshold / 100.0 * self.normalizer

		hasLackOfEyetrackingWarning = False

		out = numpy.zeros([self.logParser.nTRs, int(max(self.semanticCategories)) + 1])
		frames = None
		gaze = None
		for TR in range(self.logParser.nTRs):
			frameStart = int(TR * self.logParser.FPS * 2.0045)
			frameEnd = int((TR + 1) * self.logParser.FPS * 2.0045)
			frames = self.ParseFrames(frameStart, frameEnd, frames)

			eyetrackStart = int(TR * self.gazeFPS * 2.0045)
			eyetrackEnd = int((TR + 1) * self.gazeFPS * 2.0045)
			gaze = self.gaze[eyetrackStart:eyetrackEnd, :]

			if (((eyetrackStart >= self.gaze.shape[0]) or (eyetrackEnd >= self.gaze.shape[0])) and (not hasLackOfEyetrackingWarning)):
				print("Warning: not enough eyetracking data starting at TR {}. Values will be zeroed".format(TR))
				hasLackOfEyetrackingWarning = True

			scale = float(self.gazeFPS) / self.logParser.FPS	# number of eyetracking points per frame
			if scale < 1:
				raise ValueError("Eyetracking is slower than frames?")

			nFrames = 0.0
			for i in range(gaze.shape[0]):
				frame = int(i / scale)
				if frame >= frames.shape[0]:
					frame = frames.shape[0] - 1
				if numpy.any(numpy.isnan(gaze[i, :])):
					continue
				nFrames += 1
				y, x = circle(gaze[i, 1], gaze[i, 0], radius, [height, width])
				pixelValues = frames[frame, y, x]
				for category in range(int(max(self.semanticCategories) + 1)):
					pixels = numpy.sum(pixelValues == category)
					pixels -= pixelThreshold
					out[TR, category] +=  pixels / self.normalizer if pixels > 0 else 0

			out[TR, :] /= (nFrames * 0.1)	# normalizer changes if number of frames include blinks

			print('{}/{} TRs parsed'.format(TR + 1, self.logParser.nTRs), end = '\r')
		return numpy.nan_to_num(out)