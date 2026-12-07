import numpy
from typing import List

try:
	from scenesurfaces.features import compute_distance_orientation_bins as ComputeDistanceNormalBins
	from scenesurfaces.features import NORM_BIN_CENTERS as NORMAL_BIN_CENTERS
except:
	print('No scene structure files')
	def ComputeDistanceNormalBins(*args):
		raise ImportError("Missing scene surfaces library")
	NORMAL_BIN_CENTERS = None

from Driving.FrameParsers.FrameParserBase import FrameParser
from Driving.FrameParsers import DepthParser

class NormalsParser(FrameParser):
	"""
	Class for parsing surface normal images
	"""
	def __init__(self, logFileName, frameFolder, otherFrameParser = None, FOV = 100, legacyParser = False, logParser = None):
		"""
		Constructor
		@param logFileName:			str, log file associated with the run
		@param frameFolder: 		str, folder containing the rendered frames
		@param FOV: 				float, horizontal FOV in degrees
		@param otherFrameParser:	FrameParser?, an existing frame parser that has a logParser
		@param legacyParser:		use legacy parser in python 3?
		@param logParser:			DemoLogParser? already constructed parser
		"""
		super(NormalsParser, self).__init__(logFileName, frameFolder, otherFrameParser, legacyParser, logParser)
		self.FOV = FOV

	def ParseFrames(self, start, end, frames = None):
		"""
		Reads in a set frames. Returns normals at each pixel, +X is right, +Y is up, +Z is away from camera, a left-handed coordinate system
		@param start:		int, start index
		@param end:			int, end index
		@param frames:		3d array? array to write data into; if non, makes a new one
		@return:	normals at each pixel in the scene, RGB channels are XYZ
		"""
		if (self.framesList is None):
			self.GetFramesList()

		if end >= len(self.framesList):
			end = len(self.framesList) - 1
			print('End index in frames extends beyond lends of frames list; truncating frames')


		if ((frames is None) or (frames.shape[0] != (end - start))):
			image = self.ReadFrame(0)
			frames = numpy.zeros([end - start, image.shape[0], image.shape[1], 3], dtype = numpy.float32)

		for frame in range(start, end):
			image = self.ReadFrame(frame)
			frames[frame - start, :, :] = image[:, :, :3]

		frames = (frames - 128.0) / 128.0

		return frames


class SceneStructureParser(NormalsParser):
	"""
	Scene parser that combines depth maps and surface normals and uses Lescroart & Gallant 2018,
	but also does angle binning
	"""
	def __init__(self, logFileName, depthFrameFolder, normalFrameFolder, FOV = 100,
				 horizontalBins = 5, depthBinBoundaries = None, normalBinCenters = NORMAL_BIN_CENTERS,
				 skyChannel = True, legacyParser = False, logParser = None, depthParser = None):
		"""
		Constructor
		@param logFileName:			str, name of condensed log file
		@param depthFrameFolder: 	str, folder for depth frames
		@param normalFrameFolder: 	str, folder for normals
		@param FOV: 				float, horizontal FOV of frames
		@param horizontalBins: 		int, number of horizontal bins
		@param depthBinBoundaries: 	float, list of depth bin boundaries
		@param normalBinCenters: 	[n x 3] array?, bin centers for normals, defaults to Mark's 1-100m logspace
		@param skyChannel:			bool, include a channel for sky, i.e. everything at far far away
		@param legacyParser:		bool, use legacy demo log parser?
		@param logParser:			DemoLogParser? already constructed parser
		@param depthParser:			Depthparser? already constructed depth parser
		"""
		super(SceneStructureParser, self).__init__(logFileName, normalFrameFolder, None, FOV, legacyParser, logParser = logParser)
		self.depthParser = depthParser
		if (self.depthParser is None):
			self.depthParser = DepthParser(logFileName, depthFrameFolder, self, FOV, legacyParser = legacyParser, logParser = logParser)
		self.FOV = FOV
		self.horizontalBins = horizontalBins
		if depthBinBoundaries is None:
			depthBinBoundaries = numpy.logspace(numpy.log10(1), numpy.log10(100), 10)
			self.depthBinBoundaries = numpy.hstack([0, depthBinBoundaries[:-1], 999])
		self.normalBinCenters = normalBinCenters
		self.skyChannel = skyChannel


	@property
	def nFeaturesPerPixel(self):
		"""
		Number of depth x normal channels
		@return:
		"""
		return (self.depthBinBoundaries.shape[0] - 1) * self.normalBinCenters.shape[0] + int(self.skyChannel)


	def ParseFeatures(self, data, destination = None):
		"""
		Parses features for this chunk
		@param data: 		3D array <x, y, feature> in which first is depth and the last 3 is normals
		@param destination:
		@return:
		"""
		destination = ComputeDistanceNormalBins(data[:, :, 1:][:, :, :, numpy.newaxis],
												data[:, :, 0][:, :, numpy.newaxis],
												None, self.normalBinCenters,
												self.depthBinBoundaries, self.skyChannel)
		return destination[0].squeeze()


	def ParseFrames(self, start, end, frames = None):
		"""
		Parses depth and surface normals
		@param start:
		@param end:
		@param frames:
		@return: 4d array [time, x, y, [X, Y, Z, D]]
		"""

		normalFrames = super(SceneStructureParser, self).ParseFrames(start, end, None)
		depthFrames = self.depthParser.ParseFrames(start, end, None)
		return numpy.concatenate((normalFrames, depthFrames[:, :, :, numpy.newaxis]), 3)


	def ParseSceneStructure(self, horizontalBins = None, depthBinBoundaries = None,
							normalBinCenters = None, skyChannel = None):
		"""
		Parses the frames. If arguments are none, uses the stored ones, if given, will overwite
		@param horizontalBins: 		int?, number of horizontal bins
		@param depthBinBoundaries: 	float?, list of depth bin boundaries
		@param normalBinCenters: 	[n x 3] array?, bin centers for normals, defaults to Mark's 1-100m logspace
		@param skyChannel:			bool?, include a channel for sky, i.e. everything at far far away
		@return:
		"""
		if horizontalBins is None:
			horizontalBins = self.horizontalBins
		else:
			self.horizontalBins = horizontalBins

		if depthBinBoundaries is None:
			depthBinBoundaries = self.depthBinBoundaries
		else:
			self.depthBinBoundaries = depthBinBoundaries

		if normalBinCenters is None:
			normalBinCenters = self.normalBinCenters
		else:
			self.normalBinCenters = normalBinCenters

		if skyChannel is None:
			skyChannel = self.skyChannel
		else:
			self.skyChannel = skyChannel

		width = self.depthParser.ReadFrame(0).shape[1]
		pixels = numpy.arange(width)
		pixelsFromCenter = pixels - width / 2
		radius = width / 2 / numpy.tan(numpy.deg2rad(self.FOV / 2))
		degrees = numpy.rad2deg(numpy.arctan(pixelsFromCenter / radius))
		edges = numpy.linspace(-self.FOV / 2, self.FOV / 2, horizontalBins + 1)
		horizontalBinBoundaries = []
		for i in range(edges.shape[0]):
			horizontalBinBoundaries.append(numpy.argmin(numpy.abs(degrees - edges[i])))

		depthFrames = None
		normalFrames = None

		nFeatures = (depthBinBoundaries.shape[0] - 1) * normalBinCenters.shape[0]
		if skyChannel:
			nFeatures += 1

		features = numpy.zeros([self.depthParser.logParser.nTRs, nFeatures * horizontalBins])
		for TR in range(self.depthParser.logParser.nTRs):
			start = int(TR * self.depthParser.logParser.FPS * 2.0045)
			end = int((TR + 1) * self.depthParser.logParser.FPS * 2.0045)
			depthFrames = self.depthParser.ParseFrames(start, end, depthFrames)
			normalFrames = self.ParseFrames(start, end, normalFrames)
			for hBin in range(horizontalBins):
				left = horizontalBinBoundaries[hBin]
				right = horizontalBinBoundaries[hBin + 1]
				depthChunk = numpy.moveaxis(depthFrames[:, :, left:right], 0, -1)	# mark's code has frame as the last index
				normalChunk = numpy.moveaxis(normalFrames[:, :, left:right, :3], 0, -1)
				theseFeatures = ComputeDistanceNormalBins(normalChunk, depthChunk, None, normalBinCenters,
														  depthBinBoundaries, skyChannel)[0]
				features[TR, (hBin * nFeatures):((hBin + 1) * nFeatures)] = numpy.sum(theseFeatures, 0)
			print('{}/{} TRs parsed'.format(TR + 1, self.logParser.nTRs), end = '\r')

		return features


	def GetFeatureNames(self) -> List[str]:
		out = []
		for h in range(self.horizontalBins):
			# mark's codes is for each distance bin, go through all the normals
			for v in range(self.depthBinBoundaries.shape[0] - 1):
				for n in range(self.normalBinCenters.shape[0]):
					out.append('Surface normals horizontal bin {}/{} depth bin {}/{} normal {}'.format(h + 1, self.horizontalBins,
																									   v + 1, self.depthBinBoundaries.shape[0] - 1,
																									   tuple(self.normalBinCenters[n, :])))
			if self.skyChannel:
				out.append('Surface normals horizontal bin {}/{} sky channel')
		return out