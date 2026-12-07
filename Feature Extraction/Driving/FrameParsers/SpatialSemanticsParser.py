import numpy

from Driving.FrameParsers import SemanticParser, DepthParser
from Driving.SemanticCategories import SemanticCategories, SemanticCategoryList


class SpatialSemanticsParser(object):
	"""
	Parses frameSemantics into log-polar 2d spatial bins
	"""
	def __init__(self, logFileName, semanticsFolder, DepthFolder, FOV = 100, legacyParser = False, logParser = None):
		"""
		Constructor
		@param logFileName:			str, driving xml log file
		@param semanticsFolder: 	str, folder with all the semantic frames
		@param DepthFolder: 		str, folder with all the depth frames
		@param FOV:					float, horizontal FOV of frames in degrees
		@param legacyParser:		use legacy parser in python 3?
		@param logParser:			DemoLogParser? already constructed parser
		"""
		self.semanticsParser = SemanticParser(logFileName, semanticsFolder, legacyParser = legacyParser, logParser = logParser)
		self.depthParser = DepthParser(logFileName, DepthFolder, FOV = FOV, legacyParser = legacyParser, logParser = logParser)
		self.logParser = self.semanticsParser.logParser
		self.FOV = FOV

	def ParseSpatialSemantics(self, angleBins = 7, distanceBinEdges = (5, 10, 25, 50, 100), threshold = 1):
		"""
		Parses spatial frameSemantics
		@param angleBins: 			int, number of angle bins across the frame, best to do odd number to have a frontal bin
		@param distanceBinEdges: 	list<float>, bin edges for distance bins in meters
		@param threshold:			float, soft thresholding as a percentage of the number of pixels in each angular bin
		@return:
		"""

		# do calculations to convert pixels to angles
		# to get constance angle bin edges
		distanceBins = len(distanceBinEdges) + 1
		width = self.semanticsParser.ReadFrame(0).shape[1]
		pixels = numpy.arange(width)
		pixelsFromCenter = pixels - width / 2
		radius = width / 2 / numpy.tan(numpy.deg2rad(self.FOV / 2))
		degrees = numpy.rad2deg(numpy.arctan(pixelsFromCenter / radius))
		edges = numpy.linspace(-self.FOV / 2, self.FOV / 2, angleBins + 1)
		angleBinEdges = []
		for i in range(edges.shape[0]):
			angleBinEdges.append(numpy.argmin(numpy.abs(degrees - edges[i])))

		thresholds = []	# angle bins are different pixel widths
		for i in range(len(angleBinEdges) - 1):
			binWidth = angleBinEdges[i + 1] - angleBinEdges[i]
			binPixels = binWidth * self.semanticsParser.ReadFrame(0).shape[0] * self.logParser.FPS * 2
			thresholds.append(binPixels * threshold / 100.0)

		distanceBinEdges = list(distanceBinEdges)
		distanceBinEdges.insert(0, 0)	# min distance possible is 0 meters
		distanceBinEdges.append(1001)	# max distance possible is 1000 meters

		nCategories = int(SemanticCategories.MAX_WORLD_VALUE) + 1

		out = numpy.zeros([self.logParser.nTRs, angleBins * distanceBins * nCategories])
		print(out.shape)

		semanticFrames = None
		depthFrames = None
		depthDiscretized = None
		for TR in range(self.logParser.nTRs):
			start = int(TR * self.logParser.FPS * 2.0045)
			end = int((TR + 1) * self.logParser.FPS * 2.0045)
			semanticFrames = self.semanticsParser.ParseFrames(start, end, semanticFrames)
			depthFrames = self.depthParser.ParseFrames(start, end, depthFrames)
			if (depthDiscretized is None) or (depthDiscretized.shape[0] != depthFrames.shape[0]):
				depthDiscretized = numpy.zeros_like(depthFrames, numpy.uint8)
			else:
				depthDiscretized *= 0

			# convert depthFrames from continuous to discrete depthBins
			for i in range(len(distanceBinEdges) - 1):
				depthDiscretized[numpy.logical_and(depthFrames >= distanceBinEdges[i], depthFrames < distanceBinEdges[i + 1])] = i

			# combine depth and frameSemantics into distance x semantic values
			semanticFrames += depthDiscretized * nCategories

			for angleBin in range(angleBins):
				left = angleBinEdges[angleBin]
				right = angleBinEdges[angleBin + 1]
				thesePixels = semanticFrames[:, :, left:right]
				index = angleBin * (distanceBins * nCategories)
				for distanceSemanticBin in range(distanceBins * nCategories):
					pixelCount = numpy.sum(thesePixels == distanceSemanticBin)
					pixelCount -= thresholds[angleBin]
					out[TR, index + distanceSemanticBin] = pixelCount if pixelCount > 0 else 0

			print('{}/{} TRs parsed'.format(TR + 1, self.logParser.nTRs), end = '\r')

		return out


	def GetFeatureNames(self, angleBins = 7, distanceBinEdges = (5, 10, 25, 50, 100)):
		nCategories = int(SemanticCategories.MAX_WORLD_VALUE) + 1
		distanceBins = len(distanceBinEdges) + 1
		out = []
		categoryNames = SemanticCategoryList()
		for angleBin in range(angleBins):
			for distanceBin in range(distanceBins):
				for category in range(nCategories):
					out.append('Spatial semantics horizontal bin {}/{} depth bin {}/{} {}'.format(angleBin + 1, angleBins,
																								  distanceBin + 1, distanceBins,
																								  categoryNames[category]))
		return out