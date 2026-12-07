import cv2
import numpy
import os
from skimage.transform import warp, AffineTransform
from skimage import io

class VideoTrimmer:
	"""
	Trims screencap videos to experiment length
	"""
	def __init__(self, videoFileName, length, outFileName = None):
		"""
		Constructor
		@param videoFileName:   str, input driving screencap
		@param length:          int, seconds in the run
		@param outFileName:     str?, output file name, defaults to appending -trimmed
		"""
		self.videoFileName = videoFileName
		self.length = length
		if outFileName is not None:
			self.outFileName = outFileName
		else:
			tokens = videoFileName.split('.')
			self.outFileName = tokens[0] + '-trimmed.avi'

		self.fps = 0
		self.width = 0
		self.height = 0
		self.duration = 0  # in seconds
		self.nFrames = 0

		self.TTLtemplate = numpy.load(os.path.dirname(__file__) + '/indicator-template.npy').ravel()


	def Trim(self, start = 0):
		"""
		Trims the video timewise to the start of the first TTL to the end of the run
		@param start:   int, frame at which to start looking (for multiple runs in same video)
		@return:
		"""

		inVideo = cv2.VideoCapture(self.videoFileName)

		self.width = int(inVideo.get(cv2.CAP_PROP_FRAME_WIDTH))
		self.height = int(inVideo.get(cv2.CAP_PROP_FRAME_HEIGHT))
		self.fps = inVideo.get(cv2.CAP_PROP_FPS)
		self.nFrames = int(inVideo.get(cv2.CAP_PROP_FRAME_COUNT))
		self.duration = self.nFrames / self.fps  # duration in seconds

		outVideo = cv2.VideoWriter(self.outFileName, cv2.VideoWriter_fourcc('M', 'J', 'P', 'G'), self.fps, (self.width, self.height))

		nFrames = self.length * self.fps

		success = True

		if (start > 0):
			success, frame = inVideo.read()

		isStarted = False

		framesWritten = 0
		while success:
			success, frame = inVideo.read()
			patch = frame[745:763, 1000:1018, :] > 196      # lower right corner in which TTL indicator appears
			patch = patch.mean(2)
			if (numpy.corrcoef(self.TTLtemplate, patch.ravel())[0, 1] > 0.9):
				isStarted = True
			if isStarted:
				if framesWritten < nFrames:
					outVideo.write(frame)
					framesWritten += 1
				else:
					break
		outVideo.release()
		inVideo.release()


	def TrimToFrames(self, start = None, scale = 0.125, flipColor = True, hardStart = False, grayScreenStart = True,
					 writeToDisk = True):
		"""
		Like trim, but outputs frames
		@param start:			int|str?, frame at which to start, either frame number or mm:ss;ff, else use TTL markers to figure this out
		@param scale:			float, scale of output frames
		@param flipColor:		bool, flip color dimensions?
		@param hardStart:		bool, use start as start rendering? if false, will search for ttl marker (sometimes TTL markers are not rendered in time)
		@param grayScreenStart:	bool, also use a gray screen as the start of a run? sometimes TTL markers are not rendered
		@param writeToDisk:		bool, save the trimmed frames to disk?
		@return:
		"""
		folderName = self.outFileName.split('.')[0]
		if not os.path.exists(folderName):
			os.makedirs(folderName)

		inVideo = cv2.VideoCapture(self.videoFileName)

		self.width = int(inVideo.get(cv2.CAP_PROP_FRAME_WIDTH))
		self.height = int(inVideo.get(cv2.CAP_PROP_FRAME_HEIGHT))
		self.fps = inVideo.get(cv2.CAP_PROP_FPS)
		self.nFrames = int(inVideo.get(cv2.CAP_PROP_FRAME_COUNT))
		self.duration = self.nFrames / self.fps  # duration in seconds

		nFrames = self.length * self.fps
		success = True

		if type(start) == str:
			tokens = start.split(';')
			frames = int(tokens[1])
			time = tokens[0].split(':')
			seconds = 60 * int(time[0]) + int(time[1])
			start = int(seconds * self.fps) + frames

		nFramesRead = 0
		if ((start is not None) and (start > 0)):
			while(nFramesRead < start):
				success, frame = inVideo.read()
				nFramesRead += 1

		isStarted = hardStart	# if hard starting we're starting

		transform = AffineTransform(scale = (scale, scale))
		outWidth = int(self.width * scale)
		outHeight = int(self.height * scale)

		frames = []

		framesWritten = 0
		while success:
			nFramesRead += 1
			success, frame = inVideo.read()
			if (not isStarted):
				# check for presence of indicator
				patch = frame[745:763, 1000:1018, :] > 196  # lower right corner in which TTL indicator appears
				patch = patch.mean(2)
				if (numpy.corrcoef(self.TTLtemplate, patch.ravel())[0, 1] > 0.9):
					isStarted = True
				if grayScreenStart:	# if also checking for gray screen start, i.e. eyetracking calib start
					if numpy.sum(frame[745:763, 1000:1018, :] - 137) == 0:	# gray screen is (137, 137, 137)
						inVideo.release()
						self.TrimToFrames(nFramesRead - 2, scale, flipColor, hardStart = True)
						return
			# if (start is not None):
			# 	if nFramesRead == start:
			# 		isStarted = True
			if isStarted:
				if framesWritten < nFrames:
					if (scale != 1.0):
						frame = warp(frame, transform.inverse, output_shape = (outHeight, outWidth))
						frame *= 255
						frame = frame.astype(numpy.uint8)
					if flipColor:
						frame = frame[:, :, ::-1]
					frames.append(frame)
					if (writeToDisk):
						io.imsave(folderName + '/frame-{:06d}.png'.format(framesWritten), frame)
					framesWritten += 1
				else:
					break
		inVideo.release()

		return frames