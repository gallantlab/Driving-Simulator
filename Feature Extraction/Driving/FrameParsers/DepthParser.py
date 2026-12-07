import numpy
from typing import List

from Driving.FrameParsers.FrameParserBase import FrameParser


class DepthParser(FrameParser):
	"""
	Parses the depth map outputs
	"""

	def __init__(self, logFileName, frameFolder, otherFrameParser = None, FOV = 100,
				 horizontalBins = 5, depthBinBoundaries = [5, 10, 25, 50, 100], legacyParser = False,
				 logParser = None):
		"""
		Constructor
		@param logFileName:			str, log file associated with the run
		@param frameFolder: 		str, folder containing the rendered frames
		@param FOV:					float, horizontal FOV in degrees
		@param horizontalBins:		int, number of bins to divide the horizontal view up
		@param depthBinBoundaries:	list<int>, spatial bin edges in units of meters
		@param otherFrameParser:	FrameParser?, an existing frame parser that has a logParser
		@param legacyParser:		use legacy parser in python 3?
		@param logParser:			DemoLogParser? already constructed parser
		"""
		super(DepthParser, self).__init__(logFileName, frameFolder, otherFrameParser, legacyParser, logParser)
		self.FOV = FOV
		self.depthBinBoundaries = depthBinBoundaries
		self.horizontalBins = horizontalBins
		self.horizontalBinBoundaries = None


	def ParseFrames(self, start, end, frames = None):
		"""
		Reads in a set frames.
		See https://carla.readthedocs.io/en/stable/cameras_and_sensors/#camera-depth-map for the frame parsing
		@param start:		int, start index
		@param end:			int, end index
		@param frames:		3d array? array to write data into; if non, makes a new one
		@return:	depth in meters at each pixel in each frame
		"""
		if (self.framesList is None):
			self.GetFramesList()

		if end >= len(self.framesList):
			end = len(self.framesList) - 1
			print('End index in frames extends beyond lends of frames list; truncating frames')


		normalizer = 1000.0 / (256 * 256 * 256 - 1)

		if ((frames is None) or (frames.shape[0] != (end - start))):
			image = self.ReadFrame(0)
			frames = numpy.zeros([end - start, image.shape[0], image.shape[1]])

		for frame in range(start, end):
			image = self.ReadFrame(frame)
			depth = image[:, :, 0] + 256 * image[:, :, 1] + 256 * 256 * image[:, :, 2]
			frames[frame - start, :, :] = depth * normalizer

		return frames


	@property
	def nFeaturesPerPixel(self):
		"""
		Number of depth bins
		@return:
		"""
		return len(self.depthBinBoundaries) + 1


	def ParseFeatures(self, data, destination = None):
		"""
		Parses depth features out of this chunk of data
		@param data:
		@param destination:
		@return:
		"""
		if destination is None:
			destination = numpy.zeros(self.nFeaturesPerPixel)
		destination[-1] = numpy.sum(data > self.depthBinBoundaries[-1])
		for i in range(self.nFeaturesPerPixel - 1):
			destination[i] = numpy.sum(data < self.depthBinBoundaries[i])
			data[data < self.depthBinBoundaries[i]] = 1001
		return destination


	def ParseDepth(self, horizontalBins = None, depthBinBoundaries = None):
		"""
		Parses the frames. If either argument is None, will use the one saved in the object,
		If values are given, they will overwrite the one currently in the object
		@param horizontalBins:		int?, number of bins to divide the horizontal view up
		@param depthBinBoundaries:	list<int>?, spatial bin edges in units of meters
		@return: [TR x features]
		"""
		if horizontalBins is None:
			horizontalBins = self.horizontalBins
		else:
			self.horizontalBins = horizontalBins

		if depthBinBoundaries is None:
			depthBinBoundaries = self.depthBinBoundaries
		else:
			self.depthBinBoundaries = depthBinBoundaries

		out = numpy.zeros([self.logParser.nTRs, horizontalBins * (len(depthBinBoundaries) + 1)])

		width = self.ReadFrame(0).shape[1]
		pixels = numpy.arange(width)
		pixelsFromCenter = pixels - width / 2
		radius = width / 2 / numpy.tan(numpy.deg2rad(self.FOV / 2))
		degrees = numpy.rad2deg(numpy.arctan(pixelsFromCenter / radius))
		edges = numpy.linspace(-self.FOV / 2, self.FOV / 2, horizontalBins + 1)
		if self.horizontalBinBoundaries is None:
			self.horizontalBinBoundaries = []
			for i in range(edges.shape[0]):
				self.horizontalBinBoundaries.append(numpy.argmin(numpy.abs(degrees - edges[i])))
		horizontalBinBoundaries = self.horizontalBinBoundaries

		frames = None
		for TR in range(self.logParser.nTRs):
			start = int(TR * self.logParser.FPS * 2.0045)
			end = int((TR + 1) * self.logParser.FPS * 2.0045)
			frames = self.ParseFrames(start, end, frames)
			nPixels = 1
			for hBin in range(horizontalBins):
				left = horizontalBinBoundaries[hBin]
				right = horizontalBinBoundaries[hBin + 1]
				chunk = frames[:, :, left:right]
				out[TR, hBin * (len(depthBinBoundaries) + 1) + len(depthBinBoundaries)] = numpy.sum(chunk > depthBinBoundaries[-1])
				for vBin in range(len(depthBinBoundaries)):
					out[TR, hBin * (len(depthBinBoundaries) + 1) + vBin] = numpy.sum(chunk < depthBinBoundaries[vBin])
					chunk[chunk < depthBinBoundaries[vBin]] = 1001
			out[TR, :] /= (0.1 * nPixels * self.logParser.FPS * 2)	# just a normalizer
			print('{}/{} TRs parsed'.format(TR + 1, self.logParser.nTRs), end = '\r')
		return out


	def GetFeatureNames(self) -> List[str]:
		out = []
		for h in range(self.horizontalBins):
			for v in range(len(self.depthBinBoundaries) + 1):
				out.append('Depth horizontal bin {}/{} depth bin {}/{}'.format(h + 1, self.horizontalBins, v + 1, len(self.depthBinBoundaries)))
		return out


def ConvertDepthImage(image):
	"""
	Converts a 24-bit encoded depth image to depth values
	@param image:	[h x w x 3] array, rgb encoding a 24-bit depth value
	@return: [h x w] array of converted depths in meters
	"""
	normalizer = 1000.0 / (256 * 256 * 256 - 1)

	return (image[:, :, 0] + 256 * image[:, :, 1] + 256 * 256 * image[:, :, 2]) * normalizer