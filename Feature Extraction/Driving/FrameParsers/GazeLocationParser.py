import numpy
from typing import Optional, List

from Driving.FrameParsers import DepthParser, FrameParser
from Driving.DrivingDemoLogParserBase import DrivingDemoLogParserBase

class GazeLocationParser(DepthParser):
	"""
	Estimates location of the gaze location in the world.
	See things from Edmund Rolls and other about Gaze position cells in the monkey Hippocampus
	"""

	def __init__(self, logFileName: str, frameFolder: str, gaze: numpy.ndarray, gazeFPS: Optional[int] = None,
				 otherFrameParser: Optional[FrameParser] = None, FOV: int = 110, horizontalBins: int = 5,
				 depthBinBoundaries: List[int] = [5, 10, 25, 50, 100], legacyParser: bool = False,
				 logParser: Optional[DrivingDemoLogParserBase] = None):
		"""
		Constructor
		@param logFileName:			name of condensed log file
		@param frameFolder: 		folder for the depth frames
		@param gaze: 				1d array of gaze location, assumed to be scaled to the frame size
		@param gazeFPS: 			FPS of gaze, if none, assumed to be same as frames
		@param otherFrameParser: 	existing frame parser that has a logparser
		@param FOV: 				FOV of the frames
		@param horizontalBins: 		not used for this child class
		@param depthBinBoundaries: 	not used for this child class
		@param legacyParser: 		use legacy parser in python 3?
		@param logParser: 			already constructed log parser if available
		"""

		super(GazeLocationParser, self).__init__(logFileName, frameFolder, otherFrameParser, FOV, horizontalBins, depthBinBoundaries,
												 legacyParser, logParser)
		self.gaze = gaze
		self.gazeFPS = gazeFPS if gazeFPS is not None else self.logParser.FPS


	def ParseGazeLocations(self):
		"""
		Gets an estimate of the gaze location in the 3D world
		@return:
		"""
		if not self.framesList:
			self.GetFramesList()
		im = self.ReadFrame(0)
		height = im.shape[0]
		width = im.shape[1]

		if (numpy.max(self.gaze[:, 0]) > width):
			print('Warning: gaze goes beyond frame width')
		if (numpy.max(self.gaze[:, 1]) > height):
			print('Warning: gaze goes beyond frame height')

		xPixels = numpy.arange(width)
		yPixels = numpy.arange(height)
		xPixelsFromCenter = xPixels - width / 2
		yPixelsFromCenter = yPixels - height / 2
		radius = width / 2 / numpy.tan(numpy.deg2rad(self.FOV / 2))
		xDegrees = numpy.rad2deg(numpy.arctan(xPixelsFromCenter / radius))
		yDegrees = numpy.rad2deg(numpy.arctan(yPixelsFromCenter / radius))

		# so on every frame we have the orientation of the camera
		# and also the gaze, so we can look at the gaze location,
		# calculate a rotation of the camera vector, and add the distance
		# to that rotated vector to determine the location of gaze

		# so

		# get frame-wise camera view vector (assume unit length)

		# get average? gaze location

		# this is a simple rotation in azimuth and altitude, so
		# rotate x, rotate y

		# multiply new view vector with the depth value at gaze location

		# the log file records player vehicle (x, y, z), and the camera
		# is offset from that, so
		# determine camera location by adding camera offset (see config file) to player position

		# add vector to camera (x, y, z) location