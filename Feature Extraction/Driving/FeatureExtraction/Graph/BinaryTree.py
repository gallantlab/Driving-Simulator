from typing import List, Dict, Optional

class BinaryTreeNode(object):
	"""
	Nodes used by the binary tree
	"""
	def __init__(self, id: int, isTerminal: bool = False):
		"""
		Constructor
		@param id:			ID in tree
		@param isTerminal:	is this a leaf node?
		"""
		self.id: int = int(id)
		self.isTerminal: bool = isTerminal
		self.child1: Optional[BinaryTreeNode] = None
		self.child2: Optional[BinaryTreeNode] = None
		self.parent: Optional[BinaryTreeNode] = None


	def AddChild(self, node: 'BinaryTreeNode') -> bool:
		"""
		Adds a child to this node
		@param node: node to add
		@return: success?
		"""
		if (self.child1 is not None) and (self.child2 is not None):
			return False
		if (self.child1 == node) or (self.child2 == node):
			return True
		if (self.child1 is None):
			self.child1 = node
		elif (self.child2 is None):
			self.child2 = node
		node.SetParent(self)
		return True


	def SetParent(self, parent: 'BinaryTreeNode') -> None:
		"""
		Set the parent of this node
		@param parent: new parent node
		"""
		if self.parent is None:
			self.parent = parent
		else:
			if self.parent.child1 == self:
				self.parent.child1 = None
			else:
				self.parent.child2 = None
			self.parent = parent


	def GetAllParents(self, parents: List[int] = None) -> List[int]:
		"""
		Gets all parents of a particular node up to the root
		@param parents: 	existing list of parents to append to
		@return: List of parent IDs going up the tree
		"""
		if parents is None:
			parents = []
		if (self.parent is None):
			return parents
		else:
			parents.append(self.parent.id)
			return self.parent.GetAllParents(parents)


class BinaryTree(object):
	"""
	Binary tree for representing collapsing graph nodes and edges
	"""

	def __init__(self):
		"""
		Constructor
		"""
		self.root: Optional[BinaryTreeNode] = None
		self.nodes: Dict[int, BinaryTreeNode] = {}
		self.leafs: Dict[int, BinaryTreeNode] = {}


	def AddNode(self, id: int, child1: Optional[int] = None,
				child2: Optional[int] = None, isRoot = False) -> bool:
		"""
		Adds a new node
		@param id:		id of this node
		@param child1:	id of child1, if any
		@param child2:	id of child2, if any
		@param isRoot:	is this the root node?
		@return: success of operation
		"""
		if id in self.nodes.keys():
			print('id {} already exists'.format(id))
			return False
		if (child1 is None) != (child2 is None): # xor
			print('only 1 child specified')
			return False

		newNode = BinaryTreeNode(id, isRoot)

		if (child1 is not None):
			if (child1 not in self.nodes.keys()):
				print('Child 1 not an existing node')
				return False
			else:
				newNode.AddChild(self.nodes[child1])

		if (child2 is not None):
			if (child2 not in self.nodes.keys()):
				print('Child 2 not an existing node')
				return False
			else:
				newNode.AddChild(self.nodes[child2])


		if (child1 is None) and (child2 is None):
			if isRoot:
				print('Trying to add root with no children')
				return False
			else:
				self.leafs[id] = newNode
		if isRoot:
			self.root = newNode
		self.nodes[id] = newNode


	def GetParents(self, node: int) -> List[int]:
		"""
		Gets all parent nodes of a node
		@param node: node id
		@return: id of parents of the node
		"""
		return self.nodes[node].GetAllParents()