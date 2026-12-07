import numpy

from . import FrameParsers
from . import driveUtilities

class PanoramicSceneStructureParser(object):
	"""
	Parses scene structure from multiple cameras on a vehicle
	"""
	def __init__(self, logFile, depthFolders, normalFolders, FOV = 90):
		"""
		Constructor. The items in logFiles, depthFolders, and normalFrames should
		be ordered the same.
		@param logFile:		str, xml logs for this run
		@param depthFolders:	list<str>, folders for depth frames
		@param normalFolders:	list<str>, folders for normals
		@param FOV:				float, FOV of cameras
		"""
		if (len(normalFolders) != len(depthFolders)):
			raise ValueError('Different numbers of normal and depths folders given')

		if (len(depthFolders) * FOV != 360):
			print('FOV across camera do not add up to 360 degrees')

		self.logFile = logFile
		self.depthFolders = depthFolders
		self.normalFrames = normalFolders
		self.FOV = FOV

	def ParseSceneStructure(self, angleBinsPerCamera = 5, depthBinBoundaries = None, normalBinCenters = FrameParsers.NORMAL_BIN_CENTERS,
							skyChannel = True):
		"""
		Parses all cameras and return their results horizontally concatenated. Is parallelized
		@param angleBinsPerCamera: 		int, number of angle bins PER CAMERA, should use odd number so one will be centered
		@param depthBinBoundaries: 		list<float>, depth bin boundaries, default to log space
		@param normalBinCenters: 		[n x 3] array?, bin centers for normals, defaults to Mark's defaults
		@param skyChannel: 				bool, include a channel for sky, i.e. everything at far far away?
		@return:
		"""

		def ParseOneCamera(fileSet):
			"""
			Target function to parallelize parsing cameras
			@param fileSet: 	tuple<str, str, str>, log file, depth folder, normal folder
			@return: array
			"""
			logFile = fileSet[0]
			depthFolder = fileSet[1]
			normalFolder = fileSet[2]

			parser = FrameParsers.SceneStructureParser(logFile, depthFolder, normalFolder, self.FOV)

			return parser.ParseSceneStructure(angleBinsPerCamera, depthBinBoundaries, normalBinCenters, skyChannel)

		fileSets = []
		for i in range(len(self.depthFolders)):
			fileSets.append((self.logFile, self.depthFolders[i], self.normalFrames[i]))

		cameraResults = driveUtilities.parallelize(ParseOneCamera, fileSets)

		return numpy.hstack(tuple(cameraResults))


class PanoramicSpatialSemanticsParser(object):
	"""
	Parses panoramic spatial semantics
	"""
	def __init__(self, logFile, semanticsFolders, depthFolders, FOV = 90):
		"""
		Constructor, The items in logFiles, semantics folders, and depthFolders should
		be ordered the same.
		@param logFile: 			str, xml log file for this run
		@param semanticsFolders:	list<str>, semantic segmentation folders
		@param depthFolders:		list<str>, depth folders
		@param FOV:					float, FOV of cameras
		"""
		if (len(semanticsFolders) != len(depthFolders)):
			raise ValueError('Different numbers of semantics and depth folders given')

		if (len(semanticsFolders) * FOV != 360):
			print('FOV cameras do not add up to 360 degrees')

		self.logFile = logFile
		self.semanticsFolders = semanticsFolders
		self.depthFolders = depthFolders
		self.FOV = FOV

	def ParseSpatialSemantics(self, angleBinsPerCamera, distanceBinEdges = None, threshold = 1):
		"""
		Parses panoramic spatial semantics. Note this uses logspaced 1-100 distance bins like the scene structure
		parser and not the basic Spatial Semantics Parser. Is parallelized
		@param angleBinsPerCamera: 	int, number of angle bins per camera, use an odd number to have a centered one
		@param distanceBinEdges: 	list<float>?, distance bin edges
		@param threshold: 			float, soft thresholding as a percentage of the number of pixels in each angular bin
		@return:
		"""

		if distanceBinEdges is None:
			distanceBinEdges = tuple(numpy.logspace(numpy.log10(1), numpy.log10(100), 10))

		def ParseSingleCamera(arguments):
			"""
			Parses a single camera
			@param arguments: 	tuple<str, str, str>, xml log file, semantic folder, depth folder
			@return: array
			"""
			logFile = arguments[0]
			semanticsFolder = arguments[1]
			depthFolder= arguments[2]

			parser = FrameParsers.SpatialSemanticsParser(logFile, semanticsFolder, depthFolder, self.FOV)

			return parser.ParseSpatialSemantics(angleBinsPerCamera, distanceBinEdges, threshold)

		fileSets = []
		for i in range(len(self.semanticsFolders)):
			fileSets.append((self.logFile, self.semanticsFolders[i], self.depthFolders[i]))

		cameraResults = driveUtilities.parallelize(ParseSingleCamera, fileSets)

		return numpy.hstack(tuple(cameraResults))